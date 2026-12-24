<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One field over the page, and what is wrong with it. -->
	<AppSheet v-model:open="isOpen" :title="title">
		<form class="space-y-5" novalidate @submit.prevent="change">
			<slot :problem="problem" />
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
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
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { ref, watch } from "vue";

import { getErrorText } from "@/api";
import AppSheet from "@/components/AppSheet.vue";

const props = defineProps<{
	title: string;
	action: string;
	/** What is wrong before anything is sent, or nothing. */
	check?: () => string;
	send: () => Promise<unknown>;
	/** What the leader reads after it worked. */
	thanks: string;
}>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ changed: [] }>();

const problem = ref("");
const isSending = ref(false);
watch(isOpen, () => (problem.value = ""));

async function change() {
	problem.value = props.check?.() || "";
	if (problem.value) return;
	isSending.value = true;
	try {
		await props.send();
		isOpen.value = false;
		toast.success(props.thanks);
		emit("changed");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
