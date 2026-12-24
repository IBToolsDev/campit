<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One of a few answers, each as a row that a thumb hits. -->
	<fieldset
		:aria-describedby="error ? `${id}-error` : description ? `${id}-description` : undefined"
	>
		<legend data-slot="label" class="mb-1.5">
			{{ label }}<RequiredIndicator :required="!!required" />
		</legend>
		<p
			v-if="description"
			:id="`${id}-description`"
			data-slot="description"
			class="-mt-1 mb-2 text-ink-gray-6"
		>
			{{ description }}
		</p>
		<div class="grid gap-3" :class="{ 'grid-cols-2': isShort }">
			<label
				v-for="choice in choices"
				:key="choice.value"
				class="flex min-h-12 cursor-pointer items-center gap-3 rounded-5 border border-outline-gray-5 px-4 py-3 has-[:checked]:border-accent has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent"
			>
				<input
					v-model="chosen"
					type="radio"
					class="size-5 shrink-0 border-outline-gray-5 bg-surface-base text-accent focus:outline-none focus:ring-0 focus:ring-offset-0"
					:name="id"
					:value="choice.value"
					:aria-invalid="error ? 'true' : undefined"
				/>
				<span>
					<span class="block text-lg-medium text-ink-gray-9">{{ choice.label }}</span>
					<span v-if="choice.description" class="block text-p-base text-ink-gray-6">
						{{ choice.description }}
					</span>
				</span>
			</label>
		</div>
		<p v-if="error" :id="`${id}-error`" data-slot="error" class="mt-1.5">{{ error }}</p>
	</fieldset>
</template>

<script setup lang="ts">
import { computed, useId } from "vue";

import RequiredIndicator from "@/forms/RequiredIndicator.vue";

const props = defineProps<{
	label: string;
	/** What helps to answer. */
	description?: string;
	choices: { value: string; label: string; description?: string }[];
	required?: boolean;
	error?: string;
}>();
const chosen = defineModel<string>({ required: true });

const id = useId();
/** More letters than this do not fit in half of a narrow phone. */
const LONGEST_OF_TWO = 12;
const isShort = computed(() =>
	props.choices.every((choice) => !choice.description && choice.label.length <= LONGEST_OF_TWO)
);
</script>
