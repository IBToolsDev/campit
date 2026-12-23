<template>
	<!-- Nothing is here yet: a drawing, one friendly line, one plain sentence that says how this fills, and at
	     most one action, in the middle of the page. -->
	<div class="m-auto px-2 py-10 text-center [&_.drawing]:w-32">
		<Drawing :name="drawing" />
		<component
			:is="isPage ? 'h1' : 'h2'"
			class="mt-6 text-balance text-xl-semibold text-ink-gray-9"
		>
			{{ title }}
		</component>
		<p class="mx-auto mt-2 max-w-sm text-balance text-p-lg text-ink-gray-6">{{ body }}</p>
		<div v-if="$slots.default" class="mt-6">
			<slot />
		</div>
	</div>
</template>

<script setup lang="ts">
import Drawing, { type DrawingName } from "./Drawing.vue";

defineProps<{
	drawing: DrawingName;
	title: string;
	body: string;
	/** Whether this is the whole page, which then has no other title. */
	isPage?: boolean;
}>();
</script>
