<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A photo of a person, which goes to the server together with the form around it. -->
	<div class="flex items-center gap-4">
		<Avatar class="size-20 shrink-0 text-2xl-medium" :label="label" :image="shown" />
		<div class="min-w-0 space-y-2">
			<div class="flex flex-wrap gap-2">
				<label
					class="inline-flex min-h-11 cursor-pointer items-center rounded-5 bg-surface-gray-2 px-4 text-base-medium text-ink-gray-9 focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent"
				>
					<input
						type="file"
						class="sr-only"
						accept="image/jpeg,image/png"
						:aria-describedby="noteId"
						@change="choose"
					/>
					{{ shown ? __("Change photo") : __("Add a photo") }}
				</label>
				<Button
					v-if="shown"
					size="lg"
					variant="ghost"
					class="min-h-11"
					:label="__('Remove')"
					@click="photo = null"
				/>
			</div>
			<p
				:id="noteId"
				class="text-p-base"
				:class="problem ? 'text-ink-red-7' : 'text-ink-gray-6'"
			>
				<span v-if="problem" role="alert">{{ problem }}</span>
				<template v-else>{{
					__("Only your household and the camp can see it.")
				}}</template>
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed, onBeforeUnmount, ref, useId, watch } from "vue";

import { shrink } from "@/photo";
import { __ } from "@/translate";

const props = defineProps<{ label: string; stored?: string | null }>();
/** The new photo, null to remove the stored one, or undefined to keep it. */
const photo = defineModel<Blob | null>();

const noteId = useId();
const problem = ref("");
const preview = ref("");
const shown = computed(() =>
	photo.value === undefined ? props.stored || undefined : preview.value || undefined
);

const forget = () => URL.revokeObjectURL(preview.value);
watch(photo, () => {
	forget();
	preview.value = photo.value ? URL.createObjectURL(photo.value) : "";
});
onBeforeUnmount(forget);

async function choose(event: Event) {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	if (!file) return;
	problem.value = "";
	try {
		photo.value = await shrink(file);
	} catch {
		problem.value = __("Choose a photo that is a JPG or PNG file.");
	}
	// So that the same file can be chosen again.
	input.value = "";
}
</script>
