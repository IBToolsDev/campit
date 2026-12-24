<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="__('Who knows you well?')"
		:step="steps"
		:steps="steps"
		back="/serve/apply"
		:action="__('Send application')"
		:problem="problem"
		:is-busy="isSending"
		:busy-text="__('Sending...')"
		@next="goOn"
	>
		<p class="text-p-lg text-ink-gray-7">
			{{
				__(
					"The camp writes to them and asks about you. You do not see what they answer. Please ask them before you write their address here, and name nobody from your family."
				)
			}}
		</p>
		<fieldset
			v-for="(referee, number) in draft.referees"
			:key="number"
			class="space-y-4 rounded-5 border border-outline-gray-3 px-4 pb-5 pt-1"
		>
			<legend class="px-1 text-lg-semibold text-ink-gray-9">
				{{
					draft.referees.length > 1
						? __("Referee {0}", [number + 1])
						: __("Your referee")
				}}
			</legend>
			<TextInput
				v-model="referee.name"
				required
				maxlength="140"
				autocomplete="off"
				:label="__('Full name')"
				:error="getError(referee.name, __('Enter a name.'))"
			/>
			<TextInput
				v-model="referee.email"
				type="email"
				required
				maxlength="140"
				autocomplete="off"
				:label="__('Email address')"
				:error="getError(referee.email, __('Enter an email address.'))"
			/>
			<TextInput
				v-model="referee.relationship"
				required
				maxlength="140"
				autocomplete="off"
				:label="__('How do you know each other?')"
				:description="__('Such as: she was my teacher for three years.')"
				:error="getError(referee.relationship, __('Write how you know each other.'))"
			/>
		</fieldset>
	</StepPage>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { nextTick, ref } from "vue";

import StepPage from "@/components/StepPage.vue";

import { draft } from "./draft";

defineProps<{ steps: number; problem: string; isSending: boolean }>();
const emit = defineEmits<{ next: [] }>();

/** A blank field shows no error before the first try. */
const isChecked = ref(false);
const getError = (value: string, error: string) => (isChecked.value && !value.trim() ? error : "");

async function goOn() {
	isChecked.value = true;
	const values = draft.referees.flatMap((referee) => Object.values(referee));
	if (values.every((value) => value.trim())) return emit("next");
	await nextTick();
	document.querySelector<HTMLElement>("main [aria-invalid=true]")?.focus();
}
</script>
