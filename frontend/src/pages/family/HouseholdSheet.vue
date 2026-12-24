<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The name and the address of the household. -->
	<AppSheet v-model:open="isOpen" :title="__('Name and address')">
		<form class="space-y-5" novalidate @submit.prevent="save">
			<TextInput
				v-model="values.family_name"
				maxlength="140"
				autocomplete="off"
				required
				:label="__('Household name')"
				:description="__('Such as your last name.')"
				:error="nameError"
			/>
			<TextInput
				v-for="field in FIELDS"
				:key="field.name"
				v-model="values[field.name]"
				maxlength="140"
				:autocomplete="field.autocomplete"
				:label="field.label"
			/>
			<div class="space-y-1.5">
				<!-- The phone's own list, because its picker and the browser's autofill know the countries. -->
				<label :for="countryId" data-slot="label" class="block">{{ __("Country") }}</label>
				<select
					:id="countryId"
					v-model="values.country"
					autocomplete="country-name"
					class="min-h-12 w-full rounded-5 border-outline-gray-5 bg-surface-base text-lg text-ink-gray-8"
				>
					<option value="">{{ __("Choose one") }}</option>
					<option v-for="country in family.countries" :key="country" :value="country">
						{{ __(country) }}
					</option>
				</select>
			</div>
			<TextInput
				v-model="values.home_church_name"
				maxlength="140"
				autocomplete="off"
				:label="__('Home church')"
				:description="__('Only if you have one.')"
			/>

			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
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
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, TextInput, toast } from "frappe-ui";
import { nextTick, reactive, ref, useId, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

import { getChanges, type Family, type Household } from "./types";

const props = defineProps<{ family: Family }>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [] }>();

const FIELDS = [
	{ name: "address_line1", autocomplete: "address-line1", label: __("Street address") },
	{ name: "address_line2", autocomplete: "address-line2", label: __("Apartment or unit") },
	{ name: "city", autocomplete: "address-level2", label: __("City") },
	{ name: "state", autocomplete: "address-level1", label: __("State or province") },
	{ name: "pincode", autocomplete: "postal-code", label: __("ZIP or postal code") },
] as const;

const countryId = useId();
const values = reactive({
	family_name: "",
	address_line1: "",
	address_line2: "",
	city: "",
	state: "",
	pincode: "",
	country: "",
	home_church_name: "",
});
const nameError = ref("");
const problem = ref("");
const isSaving = ref(false);
/** What the form started from, also when newer data came in the meantime. */
let stored: Partial<Household> = {};

watch(isOpen, () => {
	if (!isOpen.value) return;
	stored = props.family.household;
	for (const field of Object.keys(values) as (keyof typeof values)[])
		values[field] = stored[field] || "";
	values.country ||= props.family.camp_country || "";
	nameError.value = problem.value = "";
});

const { submit } = useChange<null, Record<string, string>>("campit.family.save_household");

async function save() {
	nameError.value = values.family_name.trim() ? "" : __("Enter the name of your household.");
	problem.value = "";
	if (nameError.value) {
		await nextTick();
		document.querySelector<HTMLElement>("form [aria-invalid=true]")?.focus();
		return;
	}

	isSaving.value = true;
	try {
		await submit(getChanges(values, stored));
		toast.success(__("Saved"));
		emit("saved");
		isOpen.value = false;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
}
</script>
