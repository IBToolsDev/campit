<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What happened with a dose when it was not simply given now, or what really happened, when somebody wrote
	     down something wrong. -->
	<AppSheet v-model:open="isOpen" :title="recorded?.by ? __('Correct') : __('What happened?')">
		<form ref="form" class="space-y-5" novalidate @submit.prevent="save">
			<p class="text-p-lg text-ink-gray-8">{{ about }}</p>
			<ChoiceField
				v-model="status"
				required
				:label="__('What happened?')"
				:choices="choices"
				:error="errors.status"
			/>
			<TextInput
				v-if="status === 'Given'"
				v-model="givenOn"
				type="datetime-local"
				:label="__('When?')"
				:description="
					slotOf && !givenBefore ? __('Leave it empty when you give it now.') : undefined
				"
			/>
			<Textarea
				v-if="isCorrection || (status && status !== 'Given')"
				v-model="reason"
				class="w-full"
				required
				:label="isCorrection ? __('Why do you correct it?') : __('Why?')"
				:error="errors.reason"
			/>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSending"
				:label="__('Save')"
			/>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Go back')"
				@click="isOpen = false"
			/>
		</form>
		<AskSheet :asked="asked" />
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, reactive, ref, useTemplateRef, watch } from "vue";

import { getErrorText, Refusal } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { fromField, toField } from "@/dates";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import AskSheet from "./AskSheet.vue";
import type { Answer, Recorded, Status } from "./nurse";
import { useAsk } from "./useAsk";

const props = defineProps<{
	/** The camper, the medicine and the pass, in words. */
	about: string;
	/** What stands there now. */
	recorded?: Recorded | null;
	/** What record_dose needs. A dose as needed has none, because it is always written down already. */
	slotOf?: { medication: string; day: string; pass_time: string };
}>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [answer: Answer] }>();

const { asked, isSending, send } = useAsk();
const form = useTemplateRef<HTMLElement>("form");
const status = ref("");
const givenOn = ref("");
const reason = ref("");
const errors = reactive({ status: "", reason: "" });
const problem = ref("");

/** Campit writes Missed by itself, and then the nurse still says what happened. */
const isCorrection = computed(() => !!props.recorded?.by || status.value === "Missed");
/** The time that stands there now, for a correction. */
const givenBefore = computed(() => props.recorded?.given_on);
const choices = computed(() => [
	{ value: "Given", label: __("Given") },
	{ value: "Refused", label: __("Refused"), description: __("The camper did not take it.") },
	{ value: "Held", label: __("Held"), description: __("You decided not to give it.") },
	{ value: "Not Needed", label: __("Not Needed") },
	...(props.recorded
		? [{ value: "Missed", label: __("Missed"), description: __("Nobody gave it.") }]
		: []),
]);

watch(isOpen, () => {
	if (!isOpen.value) return;
	status.value = reason.value = problem.value = errors.status = errors.reason = "";
	givenOn.value = givenBefore.value ? toField(givenBefore.value) : "";
});

async function save() {
	errors.status = status.value ? "" : __("Choose what happened with this dose.");
	const needsReason = isCorrection.value || status.value !== "Given";
	errors.reason = needsReason && !reason.value.trim() ? __("Write down why.") : "";
	if (errors.status || errors.reason) return showError(form.value);

	problem.value = "";
	try {
		const answer = await sendStatus(status.value as Status);
		if (answer) close(answer);
	} catch (error) {
		problem.value = getErrorText(error);
		// Somebody else was first, and now the nurse can correct it.
		if (error instanceof Refusal && error.answer.recorded)
			emit("saved", { recorded: error.answer.recorded });
	}
}

function sendStatus(status: Status): Promise<Answer | false> {
	const given_on = status === "Given" ? fromField(givenOn.value) || null : null;
	if (isCorrection.value)
		return send("campit.cmp_health.med_pass.correct_dose", {
			dose: props.recorded!.dose,
			status,
			given_on,
			correction_reason: reason.value,
		});
	return send("campit.cmp_health.med_pass.record_dose", {
		...props.slotOf,
		status,
		given_on,
		reason: reason.value,
	});
}

function close(answer: Answer) {
	isOpen.value = false;
	emit("saved", answer);
}
</script>
