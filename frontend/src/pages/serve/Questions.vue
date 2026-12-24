<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="form.title"
		:step="step"
		:steps="steps"
		back="/serve"
		:action="isLast ? __('Send application') : __('Continue')"
		:problem="problem"
		:is-busy="isUploading || isSending"
		:busy-text="isUploading ? __('Adding the file...') : __('Sending...')"
		@next="goOn"
	>
		<p v-if="form.description" class="whitespace-pre-line text-p-lg text-ink-gray-7">
			{{ form.description }}
		</p>
		<FormQuestions
			v-model:answers="draft.answers"
			:questions="form.questions"
			:errors="found"
			@uploading="isUploading = $event"
		/>
	</StepPage>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";

import StepPage from "@/components/StepPage.vue";
import { getErrors } from "@/forms/errors";
import FormQuestions from "@/forms/FormQuestions.vue";

import { draft } from "./draft";
import type { ApplicationForm } from "./types";

const props = defineProps<{
	form: NonNullable<ApplicationForm["form"]>;
	/** What the server refused, by question. */
	errors: Record<string, string>;
	step: number;
	steps: number;
	/** Whether the camp asks for no referees, so that this is all. */
	isLast: boolean;
	problem: string;
	isSending: boolean;
}>();
const emit = defineEmits<{ next: [] }>();

const isUploading = ref(false);
const found = ref(props.errors);
watch(
	() => props.errors,
	(errors) => (found.value = errors)
);

function goOn() {
	found.value = getErrors(props.form.questions, draft.answers);
	if (!Object.keys(found.value).length) emit("next");
}
</script>
