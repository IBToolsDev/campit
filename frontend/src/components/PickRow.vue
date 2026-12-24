<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One thing to pick, as a row that a thumb hits: a person, a camp week or an extra. The whole row is the
	     name of its checkbox. -->
	<label
		class="pick flex min-h-14 items-center gap-3 rounded-5 border border-outline-gray-3 px-4 py-3 text-base text-ink-gray-7"
		:class="disabled ? 'bg-surface-gray-1' : 'cursor-pointer'"
	>
		<slot name="prefix" />
		<span class="min-w-0 flex-1">
			<span class="block text-lg-medium text-ink-gray-9">{{ label }}</span>
			<slot />
		</span>
		<input
			v-model="isPicked"
			type="checkbox"
			class="size-6 shrink-0 rounded-2 border-outline-gray-5 bg-surface-base text-accent"
			:disabled="disabled"
		/>
	</label>
</template>

<script setup lang="ts">
defineProps<{ label: string; disabled?: boolean }>();
const isPicked = defineModel<boolean>({ required: true });
</script>

<style>
.pick:has(:checked:enabled) {
	border-color: var(--accent);
	box-shadow: inset 0 0 0 1px var(--accent);
}
.pick:has(:focus-visible) {
	outline: var(--focus-outline-default);
	outline-offset: 2px;
}
.pick input:focus {
	outline: none;
	box-shadow: none;
}
</style>
