<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the camp needs to know about a child before it can say which camp weeks fit. -->
	<AppSheet v-model:open="isOpen" :title="__('Add a child')">
		<form class="space-y-5" novalidate @submit.prevent="save">
			<TextInput
				v-model="values.first_name"
				maxlength="140"
				autocomplete="off"
				required
				:label="__('First name')"
				:error="errors.first_name"
			/>
			<TextInput
				v-model="values.last_name"
				maxlength="140"
				autocomplete="off"
				:label="__('Last name')"
			/>
			<TextInput
				v-model="values.birth_date"
				type="date"
				required
				:max="getToday()"
				:label="__('Birth date')"
				:error="errors.birth_date"
			/>
			<fieldset :aria-describedby="errors.gender ? 'child-gender-error' : undefined">
				<legend data-slot="label" class="mb-1.5">
					{{ __("Girl or boy") }}<RequiredIndicator required />
				</legend>
				<div class="grid grid-cols-2 gap-3">
					<label
						v-for="gender in GENDERS"
						:key="gender.value"
						class="pick flex min-h-12 cursor-pointer items-center gap-3 rounded-5 border border-outline-gray-5 px-4 text-lg-medium text-ink-gray-9"
					>
						<input
							v-model="values.gender"
							type="radio"
							name="gender"
							class="size-5 border-outline-gray-5 bg-surface-base text-accent"
							:value="gender.value"
							:aria-invalid="errors.gender ? 'true' : undefined"
						/>
						{{ gender.label }}
					</label>
				</div>
				<p v-if="errors.gender" id="child-gender-error" data-slot="error" class="mt-1.5">
					{{ errors.gender }}
				</p>
			</fieldset>
			<Select
				v-model="values.graduation_year"
				size="lg"
				variant="outline"
				class="w-full"
				:label="gradeLabel"
				:options="grades"
				:placeholder="__('Choose one')"
				:description="__('We work it out from the birth date. Change it if it is wrong.')"
			/>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="__('Add')"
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
import { Button, Select, TextInput } from "frappe-ui";
import { computed, nextTick, reactive, ref, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import { getToday } from "@/dates";
import RequiredIndicator from "@/forms/RequiredIndicator.vue";
import { __ } from "@/translate";

import { getGrades, guessGraduationYear } from "./grades";
import type { Person, Register } from "./types";

const props = defineProps<{ register: Register }>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ added: [person: string] }>();

const GENDERS = [
	{ value: "Female", label: __("Girl") },
	{ value: "Male", label: __("Boy") },
];
const EMPTY = { first_name: "", last_name: "", birth_date: "", gender: "", graduation_year: "" };
const values = reactive({ ...EMPTY });
const errors = reactive({ first_name: "", birth_date: "", gender: "" });
const problem = ref("");
const isSaving = ref(false);

const end = props.register.school_year_end;
const grades = getGrades(end);
const gradeLabel = computed(() => __("Grade in the school year {0} to {1}", [end - 1, end]));

watch(isOpen, () => {
	if (!isOpen.value) return;
	Object.assign(values, EMPTY, { last_name: props.register.last_name || "" });
	Object.assign(errors, { first_name: "", birth_date: "", gender: "" });
	problem.value = "";
});
watch(
	() => values.birth_date,
	(birthDate) => {
		if (birthDate) values.graduation_year = guessGraduationYear(birthDate, end);
	}
);

const { submit } = useChange<Person, Record<string, unknown>>("campit.family.add_person");

async function save() {
	errors.first_name = values.first_name.trim() ? "" : __("Enter the first name.");
	errors.birth_date = values.birth_date ? "" : __("Enter the birth date.");
	errors.gender = values.gender ? "" : __("Choose one.");
	problem.value = "";
	if (errors.first_name || errors.birth_date || errors.gender) {
		await nextTick();
		document.querySelector<HTMLElement>("form [aria-invalid=true]")?.focus();
		return;
	}

	isSaving.value = true;
	try {
		const child = await submit({
			...values,
			graduation_year: Number(values.graduation_year) || null,
		});
		emit("added", child!.name);
		isOpen.value = false;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
}
</script>
