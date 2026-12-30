<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The health form of one person, step by step. Each Continue keeps the step, so the family can go on later. -->
	<LoadState :resource="read">
		<StepPage
			v-if="form && step"
			:key="step"
			:title="title"
			:step="isAgain ? undefined : path.indexOf(step as StepName) + 1"
			:steps="path.length"
			:back="back"
			:action="action"
			:problem="problem"
			:is-busy="uploading.size > 0 || isSaving"
			:busy-text="uploading.size ? __('Adding the file...') : __('Saving...')"
			@next="goOn"
		>
			<NewsBox v-if="news.length" :news="news" :form="form" />
			<template v-if="step === (isAgain ? AGAIN : 'food')">
				<p v-if="form.confirmed_on && !isAgain" class="text-p-lg text-ink-gray-7">
					<StatusText
						:label="__('Finished: {0}', [formatDay(form.confirmed_on)])"
						icon="lucide-circle-check"
						ink="text-ink-green-8"
					/>
					<span v-if="form.waiting_for_nurse" class="block">{{
						__("Waiting for the nurse to read it.")
					}}</span>
				</p>
				<p class="text-p-lg text-ink-gray-7">
					{{
						__(
							"Only the people who look after health at camp read this form. Other staff see the allergies, the diet and the notes of the nurse."
						)
					}}
				</p>
			</template>
			<p v-if="step === 'contacts'" class="text-p-lg text-ink-gray-7">
				{{ __("Whom can the camp call when it does not reach you?") }}
			</p>
			<p
				v-if="step === 'sign' && isShort && !isAgain"
				class="rounded-5 bg-surface-gray-2 px-4 py-3 text-p-lg text-ink-gray-8"
			>
				{{ __("The emergency contacts are filled in already.") }}
				<RouterLink
					:to="getRoute('doctor')"
					class="inline-flex min-h-11 items-center text-lg-medium text-ink-gray-9 underline underline-offset-4"
				>
					{{ __("Look at them, the doctor and the insurance") }}
				</RouterLink>
			</p>
			<div
				v-if="elsewhere.length"
				tabindex="-1"
				class="problems rounded-5 border border-outline-red-3 p-3 text-base text-ink-gray-8"
			>
				<p class="text-base-semibold">{{ __("Please check these answers") }}</p>
				<ul>
					<li v-for="one in elsewhere" :key="one.label">
						<RouterLink
							:to="getRoute(one.step)"
							class="inline-flex min-h-11 items-center underline"
						>
							{{ one.label }}
						</RouterLink>
					</li>
				</ul>
			</div>

			<NewSeason v-if="step === AGAIN" ref="season" :health="health" :get-route="getRoute" />
			<FormQuestions
				v-else
				:questions="questions"
				:answers="values"
				:errors="errors"
				@update:answers="Object.assign(values, $event)"
			>
				<template #takes_medications>
					<MedicineList
						v-if="values.takes_medications === 'Yes' || form.medications.length"
						:medicines="form.medications"
						:names="form.medication_names"
						:save="saveMedicine"
						:remove="health.removeMedicine"
					/>
				</template>
				<template v-for="paper in PAPERS" :key="paper.name" #[paper.after]>
					<FileField
						:id="paper.name"
						:label="paper.label"
						:shown="getAdded(paper.name)"
						:description="paper.description"
						:send="(file) => health.addPaper(paper.name, file)"
						:remove="() => health.removePaper(paper.name)"
						@uploading="setUploading(paper.name, $event)"
					/>
				</template>
			</FormQuestions>

			<Consents
				v-if="step === last"
				ref="consents"
				:consents="form.consents"
				@uploading="setUploading"
			/>
		</StepPage>
	</LoadState>
</template>

<script setup lang="ts">
import { toast } from "frappe-ui";
import { computed, nextTick, reactive, ref, useTemplateRef, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { getErrorText, Refusal, useKey } from "@/api";
import LoadState from "@/components/LoadState.vue";
import StatusText from "@/components/StatusText.vue";
import StepPage from "@/components/StepPage.vue";
import { formatDay } from "@/dates";
import FileField from "@/forms/FileField.vue";
import FormQuestions from "@/forms/FormQuestions.vue";
import { getShown } from "@/forms/rule";
import { __ } from "@/translate";

import Consents from "./health/Consents.vue";
import MedicineList from "./health/MedicineList.vue";
import NewsBox from "./health/NewsBox.vue";
import NewSeason from "./health/NewSeason.vue";
import {
	AGAIN,
	describe,
	DIFFERENT,
	getFirstOpen,
	getGaps,
	getPath,
	getProblems,
	getQuestions,
	getStepOf,
	getTitle,
	hasContacts,
	PAPERS,
	SAME_AS,
	type StepName,
} from "./health/steps";
import type { Paper } from "./health/types";
import { useHealthForm } from "./health/useHealthForm";

const route = useRoute();
const router = useRouter();
const person = route.params.person as string;
const health = useHealthForm(person);
const { read, form, values, news } = health;

const step = computed(() => route.params.step as StepName | typeof AGAIN | "");
/** Then one screen has all of it, and each step that the family opens from there leads back to it. */
const isAgain = computed(() => !!form.value?.is_due_again);
/** The screen that finishes the form. */
const last = computed(() => (isAgain.value ? AGAIN : "sign"));
/** Whether the contacts, the insurance and the doctor are those of another child, so that two steps are done. */
const isShort = ref(false);
const path = computed(() =>
	getPath(isShort.value && step.value !== "doctor" && step.value !== "contacts")
);
const getRoute = (name: StepName | typeof AGAIN) => `/health-form/${person}/${name}`;
const back = computed(() => {
	if (isAgain.value) return step.value === AGAIN ? "/forms" : getRoute(AGAIN);
	const before = path.value[path.value.indexOf(step.value as StepName) - 1];
	return before ? getRoute(before) : "/forms";
});

let isRead = false;
watch(
	[form, step],
	() => {
		// On the way to another page, the step is empty too.
		if (!form.value || route.name !== "health-form") return;
		if (!isRead) isShort.value = form.value.same_as.length > 0 && hasContacts(form.value);
		isRead = true;
		// The other parent can finish the form in the meantime.
		if (!step.value || (step.value === AGAIN && !isAgain.value))
			router.replace(
				getRoute(isAgain.value ? AGAIN : getFirstOpen(form.value, isShort.value))
			);
	},
	{ immediate: true }
);

const asksSame = computed(() => form.value!.same_as.length > 0 && !hasContacts(form.value!));
const questions = computed(() => {
	if (step.value === AGAIN) return [];
	const isOne = !isAgain.value;
	return getQuestions(
		step.value as StepName,
		form.value!,
		isOne && isShort.value,
		isOne && asksSame.value
	);
});
const title = computed(() =>
	getTitle(step.value as StepName | typeof AGAIN, form.value!.person.first_name)
);
const consents = useTemplateRef("consents");
const season = useTemplateRef("season");
const action = computed(() => {
	if (step.value !== last.value) return isAgain.value ? __("Save") : __("Continue");
	if (isAgain.value && !health.hasChanged.value) return __("Nothing changed");
	const isSigned = form.value!.consents.some((consent) => consent.requires_signature);
	return isSigned ? __("Sign and finish") : __("Finish");
});

async function saveMedicine(...medicine: Parameters<typeof health.saveMedicine>) {
	await health.saveMedicine(...medicine);
	delete errors.value.takes_medications;
}

const getAdded = (paper: Paper) => {
	const day = form.value!.documents[paper];
	return day ? __("Added: {0}", [formatDay(day)]) : undefined;
};
const uploading = reactive(new Set<string>());
function setUploading(field: string, isUploading: boolean) {
	if (isUploading) uploading.add(field);
	else uploading.delete(field);
}

const errors = ref<Record<string, string>>({});
/** What is missing in another step. */
const elsewhere = ref<{ label: string; step: StepName }[]>([]);
const problem = ref("");
const isSaving = ref(false);
watch(step, () => {
	errors.value = {};
	elsewhere.value = [];
	news.value = [];
	problem.value = "";
});

async function goOn() {
	problem.value = "";
	elsewhere.value = [];
	errors.value = getProblems(questions.value, values, form.value!.medications);
	if (step.value === AGAIN) elsewhere.value = getGaps(form.value!);
	const isAnswered = season.value?.check() ?? true;
	const isSigned = consents.value?.check() ?? true;
	const isOpen = elsewhere.value.length || Object.keys(errors.value).length;
	if (isOpen || !isAnswered || !isSigned) {
		await nextTick();
		return document
			.querySelector<HTMLElement>("main .problems, main [aria-invalid=true]")
			?.focus();
	}

	const here = step.value;
	isSaving.value = true;
	try {
		await health.save(getAnswers());
		if (values[SAME_AS]) await chooseContacts(values[SAME_AS]);
		if (here === last.value) await finish();
		else if (isAgain.value) router.push(getRoute(AGAIN));
		else router.push(getRoute(path.value[path.value.indexOf(here as StepName) + 1]));
	} catch (error) {
		explain(error);
	}
	isSaving.value = false;
}

/** The answers of this step. Nothing stays behind a question that is not asked any more. */
function getAnswers(): Record<string, string | null> {
	const shown = getShown(questions.value, values);
	return Object.fromEntries(
		questions.value
			.filter((question) => question.fieldname !== SAME_AS)
			.map((question) => [
				question.fieldname,
				(shown.includes(question) && values[question.fieldname]?.trim()) || null,
			])
	);
}

async function chooseContacts(source: string) {
	if (source !== DIFFERENT) await health.copyFrom(source);
	isShort.value = source !== DIFFERENT;
	if (isShort.value) values[SAME_AS] = null;
}

const getKey = useKey();

async function finish() {
	const signed = consents.value!.getSigned();
	await health.finish(getKey(signed), signed);
	toast.success(__("The health form of {0} is finished.", [form.value!.person.first_name]));
	router.replace("/forms");
}

function explain(error: unknown) {
	if (!(error instanceof Refusal)) {
		problem.value = __("The connection was lost. Tap {0} again: nothing is sent twice.", [
			action.value,
		]);
		return;
	}
	const { answer_errors, health_errors, errors: said } = error.answer;
	// The box with what is new says it.
	if (news.value.length) return;
	if (answer_errors) return consents.value?.mark(answer_errors.errors);
	if (said?.[0]?.type === "InvalidPhoneNumberError") return markPhones(said[0].message);
	problem.value = getErrorText(error);
	season.value?.check();
	for (const [name, sentence] of Object.entries<string>(health_errors || {})) {
		const place = getStepOf(name, form.value!);
		if (place === step.value) errors.value = { ...errors.value, [name]: sentence };
		else if (place)
			elsewhere.value.push({ label: describe(name, form.value!)[0], step: place });
	}
}

/** Say it at the field whose number stands in the *sentence* of the server. */
function markPhones(sentence: string) {
	const wrong = questions.value.filter(
		({ fieldname, question_type }) =>
			question_type === "Phone" &&
			values[fieldname] &&
			sentence.includes(values[fieldname]!.trim())
	);
	const message = __("Enter a phone number with at least 7 digits, such as +1 555 010 0199.");
	errors.value = Object.fromEntries(wrong.map(({ fieldname }) => [fieldname, message]));
}
</script>
