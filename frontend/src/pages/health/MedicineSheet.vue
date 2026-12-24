<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Add a medicine that comes to camp, change it, or take it out. -->
	<AppSheet
		v-model:open="isOpen"
		:title="medicine ? medicine.medication_name : __('Add a medicine')"
	>
		<form class="space-y-5" novalidate @submit.prevent="keep">
			<TextInput
				v-model="values.medication_name"
				required
				maxlength="140"
				autocomplete="off"
				:list="`${id}-names`"
				:label="__('Name of the medicine')"
				:error="errors.medication_name"
			/>
			<datalist :id="`${id}-names`">
				<option v-for="name in names" :key="name" :value="name" />
			</datalist>
			<TextInput
				v-model="values.dose"
				required
				maxlength="140"
				autocomplete="off"
				:label="__('How much?')"
				:description="__('Such as 1 tablet or 5 ml.')"
				:error="errors.dose"
			/>
			<TextInput
				v-model="values.reason"
				maxlength="140"
				autocomplete="off"
				:label="__('What is it for?')"
			/>

			<fieldset :aria-describedby="errors.when ? `${id}-when` : undefined">
				<legend data-slot="label">
					{{ __("When?") }}<RequiredIndicator :required="true" />
				</legend>
				<Checkbox
					v-for="[field, label] in TIMES"
					:key="field"
					v-model="values[field]"
					padded
					size="md"
					class="min-h-11 w-full justify-center !px-0"
					:label="label"
					:aria-invalid="errors.when ? 'true' : undefined"
				/>
				<TextInput
					v-if="values.has_other_time"
					v-model="values.other_time"
					type="time"
					class="mb-2"
					:label="__('At what time?')"
				/>
				<Checkbox
					v-model="values.is_prn"
					padded
					size="md"
					class="min-h-11 w-full justify-center !px-0"
					:label="__('Only when needed')"
				/>
				<Textarea
					v-if="values.is_prn"
					v-model="values.prn_instructions"
					class="w-full"
					:label="__('When is it needed?')"
				/>
				<p v-if="errors.when" :id="`${id}-when`" data-slot="error" class="mt-1.5">
					{{ errors.when }}
				</p>
			</fieldset>

			<Button
				v-if="!isMore"
				size="lg"
				class="min-h-11"
				icon-left="lucide-chevron-down"
				:label="__('More')"
				@click="showMore"
			/>
			<template v-else>
				<div class="space-y-1.5">
					<label :for="`${id}-route`" data-slot="label" class="block">
						{{ __("How is it given?") }}
					</label>
					<select
						:id="`${id}-route`"
						ref="route"
						v-model="values.route"
						class="min-h-12 w-full rounded-5 border-outline-gray-5 bg-surface-base text-lg text-ink-gray-8"
					>
						<option value="">{{ __("Choose one") }}</option>
						<option v-for="[value, label] in ROUTES" :key="value" :value="value">
							{{ label }}
						</option>
					</select>
				</div>
				<Textarea
					v-model="values.instructions"
					class="w-full"
					:label="__('Instructions')"
					:description="__('Such as: with food.')"
				/>
				<Checkbox
					v-model="values.self_carry"
					padded
					size="md"
					class="min-h-11 w-full justify-center !px-0"
					:label="__('They carry it themselves')"
					:description="__('Such as an inhaler.')"
				/>
			</template>

			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="medicine ? __('Save') : __('Add')"
			/>
			<Button
				v-if="medicine"
				size="lg"
				variant="ghost"
				theme="red"
				class="min-h-11 w-full"
				:label="isSure ? __('Yes, remove it') : __('Remove')"
				@click="isSure ? send(remove) : (isSure = true)"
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
import { Button, Checkbox, Textarea, TextInput } from "frappe-ui";
import { nextTick, reactive, ref, useId, useTemplateRef, watch } from "vue";

import { getErrorText } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import RequiredIndicator from "@/forms/RequiredIndicator.vue";
import { __ } from "@/translate";

import type { Medicine } from "./types";

const props = defineProps<{
	/** What to change. Without one, this adds a medicine. */
	medicine?: Medicine;
	names: string[];
	save: (values: Record<string, unknown>) => Promise<unknown>;
	remove: () => Promise<unknown>;
}>();
const isOpen = defineModel<boolean>("open", { required: true });

const TIMES = [
	["at_breakfast", __("At breakfast")],
	["at_lunch", __("At lunch")],
	["at_dinner", __("At dinner")],
	["at_bedtime", __("At bedtime")],
	["has_other_time", __("At another time")],
] as const;
const ROUTES = [
	["By Mouth", __("By mouth")],
	["Inhaled", __("Inhaled")],
	["On the Skin", __("On the skin")],
	["Eye Drops", __("Eye drops")],
	["Ear Drops", __("Ear drops")],
	["Nose Spray", __("Nose spray")],
	["Injection", __("Injection")],
	["Other", __("Another way")],
];
const EMPTY = {
	medication_name: "",
	dose: "",
	reason: "",
	at_breakfast: false,
	at_lunch: false,
	at_dinner: false,
	at_bedtime: false,
	has_other_time: false,
	other_time: "",
	is_prn: false,
	prn_instructions: "",
	route: "",
	instructions: "",
	self_carry: false,
};

const id = useId();
const values = reactive({ ...EMPTY });
const errors = reactive({ medication_name: "", dose: "", when: "" });
const problem = ref("");
const isSaving = ref(false);
/** The rare fields show after a tap, or when one of them has something in it. */
const isMore = ref(false);
const route = useTemplateRef<HTMLElement>("route");
/** The second tap removes it. */
const isSure = ref(false);

async function showMore() {
	isMore.value = true;
	await nextTick();
	// The button with the focus is gone.
	route.value?.focus();
}

function fill() {
	Object.assign(values, EMPTY);
	for (const [field, value] of Object.entries(props.medicine || {}))
		if (field in EMPTY && value) Object.assign(values, { [field]: value === 1 || value });
	values.has_other_time = !!values.other_time;
	isMore.value = !!(values.route || values.instructions || values.self_carry);
	isSure.value = false;
}

watch(isOpen, () => {
	if (!isOpen.value) return;
	fill();
	problem.value = errors.medication_name = errors.dose = errors.when = "";
});

/** What the camp changed meanwhile takes the place of what stands here, so that a second tap does not turn it back. */
watch(
	() => JSON.stringify(props.medicine),
	(fresh, before) => isOpen.value && fresh && before && fill()
);

async function keep() {
	const { has_other_time, ...medicine } = values;
	if (!has_other_time) medicine.other_time = "";
	const isTimed = TIMES.some(([field]) => field in medicine && values[field]);
	errors.medication_name = medicine.medication_name.trim() ? "" : __("Enter the name.");
	errors.dose = medicine.dose.trim() ? "" : __("Enter how much of it.");
	errors.when =
		isTimed || medicine.other_time || medicine.is_prn
			? ""
			: __("Choose when this medicine is given.");
	if (errors.medication_name || errors.dose || errors.when) {
		await nextTick();
		return document.querySelector<HTMLElement>("[role=dialog] [aria-invalid=true]")?.focus();
	}
	await send(() => props.save(medicine));
}

async function send(change: () => Promise<unknown>) {
	isSaving.value = true;
	problem.value = "";
	try {
		await change();
		isOpen.value = false;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
}
</script>
