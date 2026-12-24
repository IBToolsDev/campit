<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A question whose answer is a file. It is kept as a private file at once, and the answer is its address. -->
	<FileField
		:id="id"
		:label="label"
		:shown="modelValue.split('/').pop()"
		:required="required"
		:description="description"
		:error="error"
		:send="send"
		:remove="async () => emit('update:modelValue', '')"
		@uploading="emit('uploading', $event)"
	/>
</template>

<script setup lang="ts">
import { sendFile } from "@/photo";

import FileField from "./FileField.vue";

defineProps<{
	id: string;
	label: string;
	required: boolean;
	modelValue: string;
	description?: string;
	error?: string;
}>();
const emit = defineEmits<{
	"update:modelValue": [value: string];
	uploading: [isUploading: boolean];
}>();

async function send(file: File): Promise<void> {
	const sent = await sendFile<{ file_url: string }>("campit.uploads.add_file", file);
	emit("update:modelValue", sent.file_url);
}
</script>
