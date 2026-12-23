<template>
	<!-- One of the small drawings: gray lines, and one part in the accent (drawings/README.md). -->
	<!-- eslint-disable-next-line vue/no-v-html -->
	<div aria-hidden="true" v-html="files[`../drawings/${name}.svg`]" />
</template>

<script lang="ts">
const files = import.meta.glob<string>("../drawings/*.svg", {
	query: "?raw",
	import: "default",
	eager: true,
});

export type DrawingName =
	| "backpack"
	| "badge"
	| "bunk"
	| "cabin"
	| "campfire"
	| "canoe"
	| "care"
	| "cloud"
	| "done"
	| "first-aid"
	| "pines"
	| "postcard"
	| "search"
	| "signpost"
	| "sunrise"
	| "tent"
	| "whistle";
</script>

<script setup lang="ts">
defineProps<{ name: DrawingName }>();
</script>
