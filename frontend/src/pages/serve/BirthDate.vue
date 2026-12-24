<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The camp knows a new account only by its name, and it takes adults. -->
	<StepPage
		:title="__('When were you born?')"
		:step="1"
		:steps="steps"
		back="/serve"
		:action="__('Continue')"
		:is-busy="isSaving"
		@next="save"
	>
		<TextInput
			v-model="birthDate"
			type="date"
			autocomplete="bday"
			required
			:label="__('Birth date')"
			:description="__('Only adults can serve. The camp keeps this date with your name.')"
			:error="problem"
		/>
	</StepPage>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { nextTick, ref } from "vue";

import { getErrorText, useChange } from "@/api";
import StepPage from "@/components/StepPage.vue";
import { __ } from "@/translate";

const props = defineProps<{ person: string; steps: number }>();
const emit = defineEmits<{ saved: [] }>();

const birthDate = ref("");
const problem = ref("");
const isSaving = ref(false);
const { submit } = useChange<unknown, { person: string; birth_date: string }>(
	"campit.family.save_person"
);

async function save() {
	problem.value = birthDate.value ? "" : __("Enter your birth date.");
	if (!problem.value) {
		isSaving.value = true;
		try {
			await submit({ person: props.person, birth_date: birthDate.value });
			return emit("saved");
		} catch (error) {
			problem.value = getErrorText(error);
			isSaving.value = false;
		}
	}
	await nextTick();
	document.querySelector<HTMLElement>("main [aria-invalid]")?.focus();
}
</script>
