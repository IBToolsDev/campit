<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A photo or a PDF, which goes to the camp at once. A phone offers its camera for it. -->
	<div :id="id" class="space-y-1.5" role="group" :aria-labelledby="`${id}-label`">
		<div :id="`${id}-label`" data-slot="label">
			{{ label }}<RequiredIndicator :required="!!required" />
		</div>
		<div v-if="shown" class="flex min-h-11 items-center gap-3">
			<span class="min-w-0 flex-1 truncate text-base text-ink-gray-8">{{ shown }}</span>
			<Button
				size="lg"
				class="min-h-11"
				:label="__('Remove')"
				:aria-describedby="`${id}-label`"
				:loading="isBusy"
				@click="work(() => remove())"
			/>
		</div>
		<label
			v-else
			class="flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-5 border border-outline-gray-5 px-3 py-2 text-lg text-ink-gray-8 focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent"
		>
			<input
				type="file"
				class="sr-only"
				accept="image/jpeg,image/png,application/pdf"
				:aria-describedby="`${id}-note`"
				:aria-invalid="problem ? 'true' : undefined"
				:disabled="isBusy"
				@change="choose"
			/>
			<span class="lucide-camera size-5 shrink-0" aria-hidden="true" />
			{{ isBusy ? __("Adding the file...") : __("Choose a photo or PDF") }}
		</label>
		<p
			:id="`${id}-note`"
			class="text-p-base"
			:class="problem ? 'is-error' : 'text-ink-gray-6'"
		>
			<span v-if="problem" role="alert">{{ problem }}</span>
			<template v-else>{{ description }}</template>
		</p>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { getErrorText } from "@/api";

import RequiredIndicator from "./RequiredIndicator.vue";

const props = defineProps<{
	id: string;
	label: string;
	/** What stands there once the camp has the file. */
	shown?: string;
	required?: boolean;
	description?: string;
	error?: string;
	send: (file: File) => Promise<unknown>;
	remove: () => Promise<unknown>;
}>();
const emit = defineEmits<{
	/** Whether a file is still on its way. The screen waits with its button. */
	uploading: [isUploading: boolean];
}>();

const isBusy = ref(false);
watch(isBusy, (isNow) => emit("uploading", isNow));
// Another answer can hide this field before the file has arrived.
onBeforeUnmount(() => emit("uploading", false));
const failure = ref("");
const problem = computed(() => failure.value || props.error);

async function choose(event: Event): Promise<void> {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	if (!file) return;
	await work(() => props.send(file));
	// So that the same file can be chosen again.
	input.value = "";
}

async function work(change: () => Promise<unknown>): Promise<void> {
	isBusy.value = true;
	failure.value = "";
	try {
		await change();
	} catch (error) {
		failure.value = getErrorText(error);
	}
	isBusy.value = false;
}
</script>
