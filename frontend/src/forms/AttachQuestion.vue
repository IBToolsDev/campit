<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A photo or a PDF. It is uploaded as a private file at once, and the answer is its address. -->
	<div :id="id" class="space-y-1.5" role="group" :aria-labelledby="`${id}-label`">
		<div :id="`${id}-label`" data-slot="label">
			{{ label }}<RequiredIndicator :required="required" />
		</div>
		<div v-if="modelValue" class="flex min-h-11 items-center gap-3">
			<span class="min-w-0 flex-1 truncate text-base text-ink-gray-8">
				{{ modelValue.split("/").pop() }}
			</span>
			<Button
				size="lg"
				class="min-h-11"
				:label="__('Remove')"
				@click="emit('update:modelValue', '')"
			/>
		</div>
		<label
			v-else
			class="flex min-h-11 cursor-pointer items-center justify-center rounded-5 border border-outline-gray-2 px-3 text-base text-ink-gray-8 focus-within:outline focus-within:outline-2 focus-within:outline-offset-2"
		>
			<input
				type="file"
				class="sr-only"
				accept="image/jpeg,image/png,application/pdf"
				:aria-describedby="`${id}-note`"
				:disabled="isUploading"
				@change="upload"
			/>
			{{ isUploading ? __("Adding the file...") : __("Choose a photo or PDF") }}
		</label>
		<p :id="`${id}-note`" class="text-p-sm" :class="problem ? 'is-error' : 'text-ink-gray-6'">
			<span v-if="problem" role="alert">{{ problem }}</span>
			<template v-else>{{ description }}</template>
		</p>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, onBeforeUnmount, ref, watch } from "vue";

import RequiredIndicator from "./RequiredIndicator.vue";
import { getPlainText } from "@/api";
import { shrink } from "@/photo";
import { __ } from "@/translate";

/** In pixels, as in campit/uploads.py. */
const LONGEST_SIDE = 1600;

const props = defineProps<{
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

const isUploading = ref(false);
watch(isUploading, (isNow) => emit("uploading", isNow));
// Another answer can hide this question before the file has arrived.
onBeforeUnmount(() => emit("uploading", false));
const failure = ref("");
const problem = computed(() => failure.value || props.error);

async function upload(event: Event): Promise<void> {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	if (!file) return;

	isUploading.value = true;
	failure.value = "";
	const { data, errors } = await send(file);
	isUploading.value = false;
	input.value = "";
	if (data) emit("update:modelValue", data.file_url);
	else
		failure.value = errors?.[0]
			? getPlainText(errors[0].message)
			: __("The file was not added. Check your internet connection, and try again.");
}

type Answer = { data?: { file_url: string }; errors?: { message: string }[] };

/** Keep *file* on the server (campit/uploads.py). A photo gets small first, and what is no photo goes as it is. */
async function send(file: File): Promise<Answer> {
	const body = new FormData();
	const small = file.type.startsWith("image/")
		? await shrink(file, LONGEST_SIDE).catch(() => file)
		: file;
	body.append("file", small, file.name);
	const answer = await fetch("/api/v2/method/campit.uploads.add_file", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": window.csrf_token || "", Accept: "application/json" },
		body,
	}).catch(() => null);
	if (answer?.status === 413)
		return { errors: [{ message: __("This file is too large. Add a photo of the page.") }] };
	return (await answer?.json().catch(() => null)) ?? {};
}
</script>
