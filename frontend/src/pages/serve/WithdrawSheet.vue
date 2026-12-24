<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The one question before an application is taken back. -->
	<AppSheet v-model:open="isOpen" :title="__('Withdraw your application?')">
		<p class="text-p-lg text-ink-gray-7">
			{{
				application.referees.length
					? __("The camp does not look at it any more, and your referees cannot answer.")
					: __("The camp does not look at it any more.")
			}}
		</p>
		<p v-if="problem" role="alert" class="mt-4 text-base text-ink-red-7">{{ problem }}</p>
		<div class="mt-5 space-y-2">
			<Button
				variant="solid"
				theme="red"
				size="lg"
				class="stop-action min-h-12 w-full"
				:loading="isSending"
				:label="__('Withdraw')"
				@click="withdraw"
			/>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Keep it')"
				@click="isOpen = false"
			/>
		</div>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { ref, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

import type { Application } from "./types";

const props = defineProps<{ application: Application }>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ withdrawn: [] }>();

const problem = ref("");
const isSending = ref(false);
watch(isOpen, () => (problem.value = ""));

const { submit } = useChange<null, { application: string }>(
	"campit.staff_applications.withdraw_application"
);

async function withdraw() {
	isSending.value = true;
	try {
		await submit({ application: props.application.name });
		isOpen.value = false;
		toast.success(__("Your application is withdrawn."));
		emit("withdrawn");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
