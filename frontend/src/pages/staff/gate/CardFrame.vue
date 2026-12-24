<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A household, a group or the staff of a camp week. The staff starts closed, because it is a long list. -->
	<article class="rounded-5 border border-outline-gray-3 px-4 py-3" :aria-labelledby="titleId">
		<component
			:is="isClosed === undefined ? 'div' : 'button'"
			class="flex min-h-11 w-full items-center gap-3 text-start"
			v-bind="isClosed === undefined ? {} : { type: 'button', 'aria-expanded': !isShut }"
			@click="isShut = !isShut && isClosed !== undefined"
		>
			<span class="min-w-0 flex-1">
				<h2 :id="titleId" class="break-words text-xl-semibold text-ink-gray-9">
					{{ title }}
				</h2>
				<span v-if="about" class="block text-base text-ink-gray-7">{{ about }}</span>
			</span>
			<span
				v-if="isClosed !== undefined"
				class="lucide-chevron-down size-5 shrink-0 text-ink-gray-7"
				:class="{ 'rotate-180': !isShut }"
				aria-hidden="true"
			/>
		</component>
		<slot v-if="!isShut" />
	</article>
</template>

<script setup lang="ts">
import { ref, useId } from "vue";

const props = withDefaults(
	defineProps<{
		title: string;
		about?: string | null;
		/** Whether it starts closed. Without this it can't close. */
		isClosed?: boolean;
	}>(),
	{ about: null, isClosed: undefined }
);
const titleId = useId();
const isShut = ref(props.isClosed ?? false);
</script>

<style>
/* The buttons of a card stay in reach of the thumb while its list is longer than the screen. */
.gate-actions {
	position: sticky;
	bottom: 0;
	margin-top: 0.25rem;
	padding-block: 0.5rem;
	background-color: var(--surface-base);
}
.gate-actions > * + * {
	margin-top: 0.5rem;
}
</style>
