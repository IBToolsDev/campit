<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The way from one page to the other, when both are under one tab of the phone. -->
	<nav v-if="isHere" class="flex gap-2 px-5 pt-4" :aria-label="__('Serving')">
		<RouterLink
			v-for="page in extras"
			:key="page.route"
			:to="page.route"
			class="flex min-h-11 flex-1 items-center justify-center gap-2 rounded-5 border border-outline-gray-3 px-3 text-base-medium text-ink-gray-7"
			active-class="!border-outline-gray-5 bg-surface-gray-2 !text-ink-gray-9"
		>
			<span class="size-5 shrink-0" :class="page.icon" aria-hidden="true" />
			{{ page.label }}
		</RouterLink>
	</nav>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

import { extras } from "@/navigation";

const route = useRoute();
const router = useRouter();
const isHere = computed(() =>
	extras.some((page) => router.resolve(page.route).name === route.name)
);
</script>
