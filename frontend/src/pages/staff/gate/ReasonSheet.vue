<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The question why, before something that the camp must be able to look up later. -->
	<AppSheet v-model:open="isOpen" :title="title">
		<form class="space-y-5" novalidate @submit.prevent="submit">
			<slot />
			<TextInput
				v-model="reason"
				maxlength="140"
				required
				:label="__('Why?')"
				:error="missing"
			/>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<div class="space-y-2">
				<Button
					type="submit"
					variant="solid"
					size="lg"
					class="min-h-12 w-full"
					:class="{ 'main-action': !isDisabled }"
					:disabled="isDisabled"
					:loading="isSending"
					:label="action"
				/>
				<Button
					size="lg"
					variant="ghost"
					class="min-h-11 w-full"
					:label="__('Go back')"
					@click="isOpen = false"
				/>
			</div>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, TextInput } from "frappe-ui";
import { ref, watch } from "vue";

import { getErrorText } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

const props = defineProps<{
	title: string;
	action: string;
	isDisabled?: boolean;
	/** The change. The sheet closes after it, unless it returns true, and says what went wrong when it throws. */
	send: (reason: string) => Promise<boolean | void>;
}>();
const isOpen = defineModel<boolean>("open", { required: true });

const reason = ref("");
const missing = ref("");
const problem = ref("");
const isSending = ref(false);
watch(isOpen, () => (reason.value = missing.value = problem.value = ""));

async function submit() {
	problem.value = "";
	missing.value = reason.value.trim() ? "" : __("Write down why.");
	if (missing.value || isSending.value) return;
	isSending.value = true;
	try {
		isOpen.value = !!(await props.send(reason.value.trim()));
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
