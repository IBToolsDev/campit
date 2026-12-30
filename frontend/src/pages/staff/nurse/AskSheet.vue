<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One question of useAsk(), and the answer of the nurse. -->
	<AppSheet v-model:open="isOpen" :title="shown?.title ?? ''">
		<form v-if="shown" class="space-y-5" novalidate @submit.prevent="answer">
			<p v-if="shown.text" class="text-p-lg text-ink-gray-8">{{ shown.text }}</p>
			<TextInput
				v-if="shown.kind === 'number'"
				v-model="value"
				inputmode="decimal"
				autocomplete="off"
				:label="shown.label"
				:error="error"
			/>
			<Textarea
				v-else-if="shown.kind === 'text'"
				v-model="value"
				class="w-full"
				:label="shown.label"
				:error="error"
			/>
			<TextInput
				v-else-if="shown.kind === 'moment'"
				v-model="value"
				type="datetime-local"
				:label="shown.label"
				:error="error"
			/>
			<ChoiceField
				v-else-if="shown.kind === 'choice'"
				v-model="value"
				:label="shown.label ?? shown.title"
				:choices="shown.choices!"
				:error="error"
			/>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:label="shown.action ?? __('Save')"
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
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, ref, shallowRef, watch } from "vue";

import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { __ } from "@/translate";

import type { Asked } from "./useAsk";

const props = defineProps<{ asked?: Asked }>();

/** The last question, which stays while the sheet closes. */
const shown = shallowRef<Asked>();
const value = ref("");
const error = ref("");
const isOpen = computed({
	get: () => !!props.asked,
	set: (open) => open || props.asked?.answer(),
});

watch(
	() => props.asked,
	(asked) => {
		if (!asked) return;
		shown.value = asked;
		value.value = asked.value ?? "";
		error.value = "";
	},
	{ immediate: true }
);

function answer() {
	const isEmpty = shown.value!.kind !== "yes" && !value.value.trim();
	error.value = isEmpty ? __("Please answer this.") : "";
	if (!isEmpty) props.asked?.answer(value.value.trim());
}
</script>
