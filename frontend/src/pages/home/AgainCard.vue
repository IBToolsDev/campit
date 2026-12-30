<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- For a family that was here last season, until each one is registered. -->
	<section class="mt-5 rounded-5 border border-outline-gray-3 p-4">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Camp is open again.") }}</h2>
		<p class="mt-1 text-p-lg text-ink-gray-7">{{ __("Register {0}.", [names]) }}</p>
		<Button
			size="lg"
			class="mt-4 min-h-12 w-full"
			:class="{ 'main-action': isStrong }"
			:variant="isStrong ? 'solid' : 'outline'"
			route="/register/sessions?again=1"
			:label="__('Register Again')"
		/>
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed } from "vue";

import type { Home } from "./types";

const props = defineProps<{ people: Home["again"]; isStrong: boolean }>();
const names = computed(() =>
	new Intl.ListFormat(document.documentElement.lang).format(
		props.people.map((one) => one.first_name)
	)
);
</script>
