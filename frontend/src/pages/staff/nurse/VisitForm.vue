<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One visit on one screen with one save. Without an outcome it stays open, and the camper stays "In the health
	     center" for their counselor. -->
	<LoadState :resource="camper">
		<form ref="form" class="mt-4 space-y-5" novalidate @submit.prevent="save">
			<CamperHead :camper="camper.data!" heading="h2" />
			<PhoneList :phones="camper.data!.phones" />
			<Textarea
				v-model="values.complaint"
				class="w-full"
				required
				:label="__('What is wrong?')"
				:error="errors.complaint"
			/>
			<Textarea v-model="values.assessment" class="w-full" :label="__('What do you see?')" />
			<TextInput
				v-model="values.vitals"
				autocomplete="off"
				:label="__('Temperature, pulse and more')"
			/>
			<Textarea
				v-model="values.treatment"
				class="w-full"
				:label="__('What did you do?')"
				:description="
					__(
						'Write no medicine here, or the next nurse does not find it. Use Give a Medicine.'
					)
				"
			/>
			<div>
				<ul v-if="visit?.doses.length" class="mb-2 text-p-base text-ink-gray-8">
					<li v-for="(dose, index) in visit.doses" :key="index">
						{{
							[
								dose.medication_name,
								__(dose.status),
								dose.given_on && formatMoment(dose.given_on),
							]
								.filter(Boolean)
								.join(" · ")
						}}
					</li>
				</ul>
				<Button
					size="lg"
					class="min-h-11"
					icon-left="lucide-pill"
					:loading="isSaving"
					:label="__('Give a Medicine')"
					@click="openMedicine"
				/>
			</div>
			<TextInput
				v-if="isLater"
				v-model="values.visit_on"
				type="datetime-local"
				:max="getNow()"
				:label="__('When did they come?')"
			/>
			<Button
				v-else
				size="lg"
				class="min-h-11"
				icon-left="lucide-clock"
				:label="__('It Was Earlier')"
				@click="isLater = true"
			/>

			<ChoiceField
				v-model="values.outcome"
				:label="__('How did it end?')"
				:description="
					__('With an answer here, nobody can change the visit after you save it.')
				"
				:choices="[{ value: '', label: __('Still in the health center') }, ...OUTCOMES]"
			/>
			<p v-if="leavesCamp(values.outcome)" class="text-p-base text-ink-gray-7">
				{{ __("The gate still has to check the camper out.") }}
			</p>
			<Checkbox
				v-model="values.parent_contacted"
				padded
				size="md"
				class="min-h-11 w-full justify-center !px-0"
				:label="__('I called a parent')"
			/>
			<Textarea
				v-if="values.parent_contacted || leavesCamp(values.outcome)"
				v-model="values.parent_contact_notes"
				class="w-full"
				:required="leavesCamp(values.outcome)"
				:label="__('What did they say, or did nobody answer?')"
				:error="errors.parent_contact_notes"
			/>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<BottomAction>
				<Button
					type="submit"
					variant="solid"
					size="lg"
					class="main-action min-h-12 w-full"
					:loading="isSaving"
					:label="values.outcome ? __('Save and Close') : __('Save')"
				/>
			</BottomAction>
		</form>
		<AppSheet v-model:open="isGiving" :title="__('Give a Medicine')">
			<GiveForm :person="person" :visit="visit?.visit" @given="closeMedicine" />
		</AppSheet>
	</LoadState>
</template>

<script setup lang="ts">
import { Button, Checkbox, Textarea, TextInput } from "frappe-ui";
import { reactive, ref, useTemplateRef } from "vue";

import { getErrorText, post, useKey, useRead } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import BottomAction from "@/components/BottomAction.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import LoadState from "@/components/LoadState.vue";
import { formatMoment, fromField, getNow, toField } from "@/dates";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import CamperHead from "./CamperHead.vue";
import GiveForm from "./GiveForm.vue";
import type { Camper, Phone } from "./nurse";
import PhoneList from "./PhoneList.vue";
import { leavesCamp, OUTCOMES, type Visit } from "./visit";

const props = defineProps<{
	person: string;
	/** What the camp has. Without one this is a new visit. */
	visit?: Visit;
	/** Read the visits again, so that `visit` is as the camp has it after a save. */
	reload: (visit: string) => Promise<unknown>;
}>();
const emit = defineEmits<{ done: [] }>();

const form = useTemplateRef<HTMLElement>("form");
const camper = useRead<Camper & { phones: Phone[] }>("campit.cmp_health.visits.get_person", {
	person: props.person,
});
const values = reactive({
	visit_on: props.visit ? toField(props.visit.visit_on) : "",
	complaint: props.visit?.complaint ?? "",
	assessment: props.visit?.assessment ?? "",
	treatment: props.visit?.treatment ?? "",
	vitals: props.visit?.vitals ?? "",
	outcome: props.visit?.outcome ?? "",
	parent_contacted: !!props.visit?.parent_contacted,
	parent_contact_notes: props.visit?.parent_contact_notes ?? "",
});
const isLater = ref(!!props.visit);
const errors = reactive({ complaint: "", parent_contact_notes: "" });
const problem = ref("");
const isSaving = ref(false);
const isGiving = ref(false);
const getKey = useKey();

/** Store what is typed so far. Returns whether the camp has it. */
async function store(outcome: string): Promise<boolean> {
	errors.complaint = values.complaint.trim() ? "" : __("Write down what is wrong.");
	errors.parent_contact_notes =
		leavesCamp(outcome) && !values.parent_contact_notes.trim()
			? __("Write down what you told the parent, or that nobody answered.")
			: "";
	if (errors.complaint || errors.parent_contact_notes) {
		await showError(form.value);
		return false;
	}
	const { visit } = props;
	const change = {
		visit: visit?.visit ?? null,
		person: props.person,
		values: { ...values, outcome, visit_on: fromField(values.visit_on) },
		modified: visit?.modified ?? null,
	};
	// An untouched time stays as exact as it was.
	if (visit?.visit_on.startsWith(change.values.visit_on))
		change.values.visit_on = visit.visit_on;

	isSaving.value = true;
	problem.value = "";
	try {
		const name = await post<string>("campit.cmp_health.visits.save_visit", {
			...change,
			send_key: getKey(change),
		});
		await props.reload(name);
		return true;
	} catch (error) {
		problem.value = getErrorText(error);
		return false;
	} finally {
		isSaving.value = false;
	}
}

async function save() {
	if (await store(values.outcome)) emit("done");
}

/** The dose belongs to this visit, so the camp must have the visit first. */
async function openMedicine() {
	if (await store("")) isGiving.value = true;
}

async function closeMedicine() {
	isGiving.value = false;
	await props.reload(props.visit!.visit);
}
</script>
