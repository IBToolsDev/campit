<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Add someone to the household, or change what the camp knows about them. -->
	<AppSheet v-model:open="isOpen" :title="title">
		<form class="space-y-5" novalidate @submit.prevent="save">
			<PhotoField
				v-if="person"
				v-model="photo"
				:label="person.full_name"
				:stored="person.photo"
			/>
			<TextInput
				v-model="values.first_name"
				maxlength="80"
				:autocomplete="person?.is_you ? 'given-name' : 'off'"
				required
				:label="__('First name')"
				:error="errors.first_name"
			/>
			<TextInput
				v-model="values.last_name"
				maxlength="80"
				:autocomplete="person?.is_you ? 'family-name' : 'off'"
				:label="__('Last name')"
			/>
			<TextInput
				v-if="person"
				v-model="values.nickname"
				maxlength="80"
				autocomplete="off"
				:label="__('Nickname')"
				:description="__('What friends say instead of the first name.')"
			/>

			<template v-if="isAdult">
				<TextInput
					v-model="values.primary_phone"
					type="tel"
					:autocomplete="person?.is_you ? 'tel' : 'off'"
					:label="__('Mobile phone')"
					:error="errors.primary_phone"
				/>
				<div v-if="person">
					<p data-slot="label">{{ __("Email") }}</p>
					<p class="mt-1 break-words text-lg text-ink-gray-9">
						<bdi>{{ values.primary_email }}</bdi>
					</p>
					<p data-slot="description" class="mt-1 text-ink-gray-6">
						{{ __("You sign in with it. To change it, please call the camp.") }}
					</p>
				</div>
				<template v-else>
					<TextInput
						v-model="values.primary_email"
						type="email"
						autocomplete="off"
						:label="__('Email')"
						:description="
							__(
								'With this address they can make their own account and join your household. So write only an address that is theirs.'
							)
						"
						:error="errors.primary_email"
					/>
					<ChoiceField
						v-model="role"
						:label="__('What may they do?')"
						:choices="ROLES"
					/>
				</template>
			</template>

			<div v-if="isAdult && person" class="border-t border-outline-gray-2 pt-5">
				<h3 class="text-lg-semibold text-ink-gray-9">
					{{ __("If you come to camp yourself") }}
				</h3>
				<p class="mt-1 text-p-base text-ink-gray-6">
					{{ __("Some camp weeks are for one age, or for men or women only.") }}
				</p>
			</div>
			<template v-if="person || !isAdult">
				<div v-if="person && whoChangesAge">
					<p data-slot="label">{{ __("Birth date") }}</p>
					<p v-if="person.birth_date" class="mt-1 text-lg text-ink-gray-9">
						{{ formatDay(person.birth_date) }}
					</p>
					<p data-slot="description" class="mt-1 text-ink-gray-6">{{ whoChangesAge }}</p>
				</div>
				<TextInput
					v-else
					v-model="values.birth_date"
					type="date"
					:required="!isAdult"
					:label="__('Birth date')"
					:error="errors.birth_date"
				/>
				<ChoiceField
					v-model="values.gender"
					:label="isAdult ? __('Woman or man') : __('Girl or boy')"
					:choices="isAdult ? ADULTS : CHILDREN"
					:required="!isAdult"
					:error="errors.gender"
				/>
			</template>
			<Select
				v-if="!isAdult && !needsGuardian"
				size="lg"
				variant="outline"
				class="w-full"
				:label="gradeLabel"
				:options="grades"
				:placeholder="__('Choose one')"
				:description="
					person
						? undefined
						: __('We work it out from the birth date. Change it if it is wrong.')
				"
				:model-value="values.graduation_year"
				@update:model-value="chooseGrade"
			/>

			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="person ? __('Save') : __('Add')"
			/>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Go back')"
				@click="isOpen = false"
			/>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, FrappeResponseError, Select, TextInput, toast } from "frappe-ui";
import { computed, nextTick, reactive, ref, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { formatDay } from "@/dates";
import { savePhoto } from "@/photo";
import { __ } from "@/translate";

import PhotoField from "./PhotoField.vue";
import { getChanges, type Adult, type Grade, type Person } from "./types";

const props = defineProps<{
	grades: Grade[];
	/** What someone new is probably called. */
	lastName?: string | null;
	/** Whom to change. Without one, this adds someone. */
	person?: Person | Adult;
	isAdult: boolean;
	/** The user is a child, who does not change their own age. */
	needsGuardian?: boolean;
}>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [person: string] }>();

const CHILDREN = [
	{ value: "Female", label: __("Girl") },
	{ value: "Male", label: __("Boy") },
];
const ADULTS = [
	{ value: "Female", label: __("Woman") },
	{ value: "Male", label: __("Man") },
];
const ROLES = [
	{
		value: "Adult",
		label: __("Look after the children"),
		description: __(
			"A parent or guardian. They change the children and sign them up, as you do."
		),
	},
	{
		value: "Other Adult",
		label: __("Only their own details"),
		description: __("Such as a grandparent or a grown-up child."),
	},
];
const NOT_IN_SCHOOL = "0";

const title = computed(() => {
	if (props.person) return props.person.is_you ? __("Your details") : props.person.full_name;
	return props.isAdult ? __("Add an adult") : __("Add a child");
});

/** What the user reads in place of the field for a birth date that they do not change. */
const whoChangesAge = computed(() => {
	if (props.needsGuardian)
		return __("A parent or guardian changes your birth date and your grade.");
	return props.person?.is_birth_date_kept
		? __("To change this birth date, please call the camp.")
		: "";
});

const values = reactive({
	first_name: "",
	last_name: "",
	nickname: "",
	birth_date: "",
	gender: "",
	graduation_year: "",
	primary_phone: "",
	primary_email: "",
});
const role = ref("Adult");
/** A new child gets the grade of most children of this age, until the family chooses one. */
let isGradeChosen = false;
const photo = ref<Blob | null>();
const errors = reactive({
	first_name: "",
	birth_date: "",
	gender: "",
	primary_phone: "",
	primary_email: "",
});
const problem = ref("");
const isSaving = ref(false);

watch(isOpen, () => isOpen.value && fill());

function fill() {
	const person: Partial<Adult> = props.person || {};
	const guess = guessGrade(person.birth_date || "");
	Object.assign(values, {
		first_name: person.first_name || "",
		last_name: (props.person ? person.last_name : props.lastName) || "",
		nickname: person.nickname || "",
		birth_date: person.birth_date || "",
		gender: person.gender || "",
		graduation_year: String(person.graduation_year || (guess === NOT_IN_SCHOOL ? guess : "")),
		primary_phone: person.primary_phone || "",
		primary_email: person.primary_email || "",
	});
	role.value = "Adult";
	isGradeChosen = !!props.person;
	photo.value = undefined;
	clearErrors();
}

function clearErrors() {
	for (const field of Object.keys(errors) as (keyof typeof errors)[]) errors[field] = "";
	problem.value = "";
}

const schoolYearEnd = Math.min(...props.grades.map((grade) => grade.graduation_year));
const gradeLabel = __("Grade in the school year {0} to {1}", [schoolYearEnd - 1, schoolYearEnd]);
const grades = computed(() => {
	const known = props.grades.map((grade) => ({
		label: __(grade.grade),
		value: String(grade.graduation_year),
	}));
	const { graduation_year: year, grade } = props.person || {};
	const isKnown = !year || known.some((choice) => choice.value === String(year));
	return [
		{ label: __("Not in school yet"), value: NOT_IN_SCHOOL },
		...known,
		...(isKnown ? [] : [{ label: grade ? __(grade) : String(year), value: String(year) }]),
	];
});

/** The graduation year of most children who were born on this *day*. */
function guessGrade(day: string): string {
	const grade = props.grades.find((one) => one.born_from <= day && day <= one.born_to);
	if (grade) return String(grade.graduation_year);
	return day > props.grades[0].born_to ? NOT_IN_SCHOOL : "";
}

function chooseGrade(year: unknown) {
	isGradeChosen = true;
	values.graduation_year = String(year ?? "");
}
watch(
	() => values.birth_date,
	(day) => {
		if (!isGradeChosen) values.graduation_year = guessGrade(day);
	}
);

const { submit: add } = useChange<Person, Record<string, unknown>>("campit.family.add_person");
const { submit: change } = useChange<Person, Record<string, unknown>>("campit.family.save_person");
const { submit: removePhoto } = useChange<null, { person: string }>("campit.photos.remove_photo");

async function save() {
	clearErrors();
	errors.first_name = values.first_name.trim() ? "" : __("Enter the first name.");
	if (!props.isAdult) {
		errors.birth_date = values.birth_date ? "" : __("Enter the birth date.");
		const isKnown = CHILDREN.some((choice) => choice.value === values.gender);
		errors.gender = isKnown ? "" : __("Choose one.");
	}
	if (Object.values(errors).some(Boolean)) return goToError();

	isSaving.value = true;
	try {
		emit("saved", await send());
		isOpen.value = false;
	} catch (error) {
		explain(error);
	}
	isSaving.value = false;
}

async function send(): Promise<string> {
	const { person } = props;
	if (person) {
		const changes = getChanges(values, person);
		if (Object.keys(changes).length) await change({ ...changes, person: person.name });
		const record = { person: person.name };
		if (photo.value) await savePhoto("campit.photos.save_photo", record, photo.value);
		else if (photo.value === null && person.photo) await removePhoto(record);
		toast.success(__("Saved"));
		return person.name;
	}
	const added = (await add({
		...values,
		graduation_year: values.graduation_year || null,
		household_role: props.isAdult ? role.value : "Child",
	}))!;
	toast.success(
		values.primary_email
			? __("{0} can make an account with this email address now.", [added.first_name])
			: __("{0} is in your household now.", [added.first_name])
	);
	return added.name;
}

function explain(error: unknown) {
	const type = error instanceof FrappeResponseError ? error.type : "";
	if (type === "InvalidPhoneNumberError") {
		errors.primary_phone = __("Enter a phone number, such as +1 555 010 0199.");
	} else if (type === "InvalidEmailAddressError") errors.primary_email = getErrorText(error);
	else {
		problem.value = getErrorText(error);
		return;
	}
	goToError();
}

async function goToError() {
	await nextTick();
	document.querySelector<HTMLElement>("form [aria-invalid=true]")?.focus();
}
</script>
