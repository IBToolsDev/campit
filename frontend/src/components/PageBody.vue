<template>
	<!-- The title and the width of a page, which fades in as it opens. The keyboard goes on from the title, and
	     a screen reader reads it. -->
	<div
		class="page mx-auto flex w-full max-w-3xl flex-1 flex-col px-5 pb-16 pt-6 md:px-10 md:pt-10"
	>
		<slot name="top" />
		<h1 ref="heading" tabindex="-1" class="text-3xl-semibold text-ink-gray-9 outline-none">
			{{ title }}
		</h1>
		<slot />
	</div>
</template>

<script setup lang="ts">
import { onMounted, useTemplateRef } from "vue";

import { isFirstPage } from "@/router";

defineProps<{ title: string }>();

const heading = useTemplateRef<HTMLElement>("heading");
onMounted(() => {
	if (!isFirstPage) heading.value?.focus();
});
</script>
