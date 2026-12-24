<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The questions of a report. What is typed stays only in here, and goes with this component. -->
	<form ref="form" class="mt-4 space-y-7" novalidate @submit.prevent="send">
		<p class="flex gap-2 rounded-5 bg-surface-red-2 px-4 py-3 text-lg-medium text-ink-red-8">
			<span class="lucide-siren mt-0.5 size-5 shrink-0" aria-hidden="true" />
			{{ __("Is someone in danger now? Call the emergency number first.") }}
		</p>

		<ChoiceField
			v-model="values.incident_type"
			required
			:label="__('What kind of incident?')"
			:choices="KINDS"
			:error="errors.incident_type"
		/>
		<ChoiceField
			v-model="values.severity"
			required
			:label="__('How serious is it?')"
			:choices="severities"
			:error="errors.severity"
		/>
		<PeopleField v-model="people" :campers="campers" />
		<Textarea
			v-model="values.narrative"
			required
			:rows="6"
			maxlength="5000"
			autocomplete="off"
			:label="__('What happened?')"
			:description="__('What you saw and heard yourself, in the words that were said.')"
			:error="errors.narrative"
		/>
		<Textarea
			v-model="values.action_taken"
			:rows="3"
			maxlength="5000"
			autocomplete="off"
			:label="__('What was done?')"
			:description="__('Such as who helped, and whom you called.')"
		/>
		<TextInput
			v-model="values.area"
			maxlength="140"
			autocomplete="off"
			:label="__('Where?')"
			:description="__('Such as the waterfront.')"
		/>
		<TextInput
			v-model="values.occurred_on"
			type="datetime-local"
			:max="getNow()"
			:label="__('When?')"
			:description="__('Leave it empty if it was just now.')"
		/>
		<ChoiceField
			v-if="camps.length > 1"
			v-model="values.event"
			:label="__('In which camp week?')"
			:choices="camps"
		/>
		<div>
			<Checkbox
				v-model="values.is_confidential"
				padded
				size="md"
				class="-mx-3 w-[calc(100%+1.5rem)]"
				:label="__('Confidential')"
				:description="
					__(
						'Only the person for child safety reads this. Tick it when your report is about someone on the staff.'
					)
				"
			/>
			<p class="mt-3 text-p-base text-ink-gray-7">
				{{ __("This report does not take the place of a call to the authorities.") }}
			</p>
		</div>

		<div class="space-y-3">
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSending"
				:label="__('Send Report')"
			/>
		</div>
	</form>
</template>

<script setup lang="ts">
import { Button, Checkbox, Textarea, TextInput } from "frappe-ui";
import { computed, reactive, ref, useTemplateRef } from "vue";
import { onBeforeRouteLeave } from "vue-router";

import { getErrorText, post, useKey } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import { fromField, getNow } from "@/dates";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import { useCabin } from "../cabin/camper";
import { staff } from "../staff";
import PeopleField, { type Someone } from "./PeopleField.vue";

const emit = defineEmits<{ sent: [] }>();

const KINDS = [
	{ value: "Injury", label: __("Injury") },
	{ value: "Illness", label: __("Illness") },
	{ value: "Behavior", label: __("Behavior") },
	{ value: "Safety", label: __("Safety") },
	{ value: "Property", label: __("Property") },
	{ value: "Other", label: __("Other") },
];

const form = useTemplateRef<HTMLElement>("form");
const values = reactive({
	incident_type: "",
	severity: "",
	occurred_on: "",
	area: "",
	narrative: "",
	action_taken: "",
	event: "",
	is_confidential: false,
});
const people = ref<Someone[]>([]);
const errors = reactive({ incident_type: "", severity: "", narrative: "" });
const problem = ref("");
const isSending = ref(false);
const getKey = useKey();

const severities = computed(() => [
	{ value: "Minor", label: __("Minor"), description: __("The camp should know about it.") },
	{
		value: "Serious",
		label: __("Serious"),
		description: __("Someone should look at it today."),
	},
	{
		value: "Urgent",
		label: __("Urgent"),
		description: values.is_confidential
			? __("The person for child safety gets a message at once.")
			: __("Every camp manager gets a message at once."),
	},
]);

/** Only a counselor has campers to choose from. */
const cabin = staff.data!.jobs.includes("Counselor") ? useCabin() : undefined;
const campers = computed(() => cabin?.data?.weeks.flatMap((week) => week.campers) ?? []);
/** Each camp week in which the user works now, in any job. */
const camps = computed(() => {
	const weeks = Object.values(staff.data!.sessions).flat();
	return [...new Map(weeks.map((week) => [week.name, week.title]))].map(([value, label]) => ({
		value,
		label,
	}));
});

let isSent = false;
onBeforeRouteLeave(
	() =>
		isSent ||
		!(values.narrative.trim() || values.action_taken.trim()) ||
		window.confirm(__("Leave this page? Your report is not sent yet, and it is not kept."))
);

async function send() {
	errors.incident_type = values.incident_type ? "" : __("Choose one.");
	errors.severity = values.severity ? "" : __("Choose one.");
	errors.narrative = values.narrative.trim() ? "" : __("Tell the camp what happened.");
	if (Object.values(errors).some(Boolean)) return showError(form.value);
	problem.value = "";
	isSending.value = true;
	const change = {
		values: { ...values, occurred_on: fromField(values.occurred_on) },
		people: people.value.map(({ name, registration, role }) =>
			registration ? { registration, role } : { person_name: name, role }
		),
	};
	try {
		await post("campit.incidents.report_incident", { ...change, send_key: getKey(change) });
		isSent = true;
		emit("sent");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
