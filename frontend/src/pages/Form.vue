<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One form or waiver: its questions, its text, for whom it counts, and the signature. -->
	<LoadState :resource="form">
		<StepPage
			v-if="asked"
			:title="form.data!.title"
			back="/forms"
			:action="action"
			:problem="problem"
			:is-busy="isUploading || isSending"
			:busy-text="isUploading ? __('Adding the file...') : __('Sending...')"
			@next="send"
		>
			<p v-if="hasQuestions" class="text-lg-medium text-ink-gray-8">
				{{ __("For {0}, {1}", [asked.first_name, asked.session_title]) }}
			</p>
			<CorrectionNote v-if="form.data!.note" :note="form.data!.note" />
			<p v-else-if="asked.state === 'Done'" class="text-p-lg text-ink-gray-7">
				<StateText state="Done" /><br />
				{{ __("Send it again only if something changed.") }}
			</p>
			<p v-if="form.data!.description" class="whitespace-pre-line text-p-lg text-ink-gray-7">
				{{ form.data!.description }}
			</p>
			<AnswerList v-if="parts" :rows="getRows(parts.kept, answers, last)" />
			<FormQuestions
				v-if="hasQuestions"
				v-model:answers="answers"
				:questions="parts?.open || form.data!.questions"
				:errors="answerErrors"
				:last="last"
				@uploading="isUploading = $event"
			/>
			<SignedText v-if="form.data!.body" :body="form.data!.body" />

			<fieldset v-if="!hasQuestions">
				<legend class="mb-3 text-xl-semibold text-ink-gray-9">
					{{ needsSignature ? __("For whom do you sign?") : __("For whom is this?") }}
				</legend>
				<div class="space-y-3">
					<PickRow
						v-for="one in people"
						:key="one.registration"
						:label="one.first_name"
						:model-value="picked.has(one.registration)"
						@update:model-value="pick(one.registration, $event)"
					>
						<template #prefix>
							<Avatar
								size="xl"
								class="shrink-0"
								:label="one.first_name"
								:image="one.photo || undefined"
								aria-hidden="true"
							/>
						</template>
						<span class="block">{{ one.session_title }}</span>
						<StateText v-if="one.state !== 'Missing'" :state="one.state" />
					</PickRow>
				</div>
				<p v-if="errors.people" role="alert" class="mt-2 text-base text-ink-red-7">
					{{ errors.people }}
				</p>
			</fieldset>

			<template v-if="needsSignature">
				<TextInput
					v-model="signerName"
					required
					maxlength="140"
					autocomplete="off"
					:label="__('Your full name')"
					:description="__('Your typed name is your signature.')"
					:error="signerName.trim() ? '' : errors.name"
				/>
				<Checkbox
					v-model="hasAgreed"
					required
					padded
					size="md"
					class="min-h-11 w-full justify-center !px-0"
					:label="__('I agree')"
					:error="hasAgreed ? '' : errors.agreed"
				/>
			</template>
			<template v-if="parts" #action>
				<Button
					size="lg"
					variant="ghost"
					class="mt-1 min-h-11 w-full"
					:label="__('Change something')"
					@click="parts = null"
				/>
			</template>
		</StepPage>
	</LoadState>
</template>

<script setup lang="ts">
import { Avatar, Button, Checkbox, TextInput, toast } from "frappe-ui";
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { getErrorText, post, Refusal, useKey, useRead } from "@/api";
import LoadState from "@/components/LoadState.vue";
import PickRow from "@/components/PickRow.vue";
import StepPage from "@/components/StepPage.vue";
import AnswerList from "@/forms/AnswerList.vue";
import { getErrors } from "@/forms/errors";
import FormQuestions from "@/forms/FormQuestions.vue";
import { getRows, splitOpen, type LastAnswers } from "@/forms/lastTime";
import { getSent, type Answers } from "@/forms/rule";
import SignedText from "@/forms/SignedText.vue";
import { __ } from "@/translate";

import CorrectionNote from "./forms/CorrectionNote.vue";
import StateText from "./forms/StateText.vue";
import type { Form } from "./forms/types";

const router = useRouter();
const { form: name, registration } = useRoute().params as Record<string, string>;
const form = useRead<Form>("campit.form_page.get_form", { form: name, registration });

const answers = ref<Answers>({});
const picked = reactive(new Set<string>());
const signerName = ref("");
const hasAgreed = ref(false);

const people = computed(() => form.data!.people);
/** Whom the family came for. */
const asked = computed(() => people.value.find((one) => one.registration === registration));
/** An answer about one child is none about another, so such a form is for one person. */
const hasQuestions = computed(() => form.data!.questions.length > 0);
const needsSignature = computed(() => form.data!.requires_signature);
const action = computed(() => {
	if (parts.value) return __("Nothing changed");
	return needsSignature.value ? __("Sign") : __("Send");
});

/** What the answers started from. A correction starts from what the camp sent back, which was not last time. */
const last = computed<LastAnswers>(() => {
	const { is_again, answers, open } = form.data!;
	return { answers: is_again ? answers : {}, open };
});
/** A form that is due again shows its answers in plain words first, with only what is open to fill in. */
const parts = ref<ReturnType<typeof splitOpen> | null>(null);

const stopWaiting = watch(
	() => form.data,
	async (data) => {
		if (!data) return;
		await nextTick();
		stopWaiting();
		// Another camp week of the same person takes its place in the list now.
		if (!asked.value) return router.replace("/forms");
		answers.value = data.answers;
		// Nobody signs a waiver again without reading it.
		if (data.is_again && !data.body && Object.keys(data.answers).length)
			parts.value = splitOpen(data.questions, data.answers, data);
		const open = data.people.filter((one) => one.state !== "Done");
		for (const one of hasQuestions.value ? [asked.value] : open) picked.add(one.registration);
	},
	{ immediate: true }
);

function pick(one: string, isPicked: boolean) {
	if (isPicked) picked.add(one);
	else picked.delete(one);
}

const answerErrors = ref<Record<string, string>>({});
const errors = reactive({ people: "", name: "", agreed: "" });
const problem = ref("");
const isUploading = ref(false);
const isSending = ref(false);
const getKey = useKey();

function check(): boolean {
	problem.value = "";
	answerErrors.value = getErrors(form.data!.questions, answers.value);
	errors.people = picked.size ? "" : __("Tick at least one name.");
	const isMissing = needsSignature.value && !signerName.value.trim();
	errors.name = isMissing ? __("Please type your full name.") : "";
	errors.agreed = needsSignature.value && !hasAgreed.value ? __("Please tick I agree.") : "";
	const isRight = ![answerErrors.value, errors].some((one) => Object.values(one).some(Boolean));
	if (!isRight) goToProblem();
	return isRight;
}

async function goToProblem() {
	await nextTick();
	document
		.querySelector<HTMLElement>(
			"main .problems, main [aria-invalid=true], main fieldset:has([role=alert]) input"
		)
		?.focus();
}

async function send() {
	if (!check()) return;
	const change = {
		form: name,
		registrations: [...picked],
		answers: getSent(form.data!.questions, answers.value),
		version: form.data!.version,
		signer_name: signerName.value,
		agreed: hasAgreed.value,
	};
	isSending.value = true;
	try {
		await post("campit.form_page.submit_form", { ...change, send_key: getKey(change) });
		thank();
		router.replace("/forms");
	} catch (error) {
		await explain(error);
	}
	isSending.value = false;
}

function thank() {
	const names = people.value
		.filter((one) => picked.has(one.registration))
		.map((one) => one.first_name);
	const list = new Intl.ListFormat(document.documentElement.lang).format(names);
	toast.success(
		needsSignature.value ? __("Signed for {0}.", [list]) : __("Sent for {0}.", [list])
	);
}

async function explain(error: unknown) {
	if (!(error instanceof Refusal)) {
		problem.value = __("The connection was lost. Tap {0} again: nothing is sent twice.", [
			action.value,
		]);
		return;
	}
	answerErrors.value = error.answer.answer_errors?.errors || {};
	const refused = Object.keys(answerErrors.value);
	if (parts.value?.kept.some((question) => refused.includes(question.fieldname)))
		parts.value = null;
	if (refused.length) return;
	problem.value = getErrorText(error);
	// The camp may have changed the text, and then nobody has agreed to it yet.
	const { version } = form.data!;
	await form.reload();
	if (form.data!.version !== version) hasAgreed.value = false;
}
</script>
