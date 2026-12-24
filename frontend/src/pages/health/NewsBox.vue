<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What someone else changed while the user had the form open. It takes the focus, so that nobody misses it. -->
	<div
		ref="box"
		tabindex="-1"
		role="alert"
		class="rounded-5 border border-outline-gray-5 px-4 py-3 text-p-lg text-ink-gray-8"
	>
		<p class="text-lg-semibold text-ink-gray-9">
			{{ __("Someone changed this form in the meantime. Please look at it again.") }}
		</p>
		<ul class="mt-2 space-y-1">
			<li v-for="[label, value] in lines" :key="label" class="break-words">
				<span class="text-lg-medium text-ink-gray-9">{{ label }}</span>
				<span v-if="value" class="block whitespace-pre-line">{{ value }}</span>
			</li>
		</ul>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, useTemplateRef, watch } from "vue";

import { __ } from "@/translate";

import { describe } from "./steps";
import type { HealthForm } from "./types";
import type { News } from "./useHealthForm";

const props = defineProps<{ news: News; form: HealthForm }>();
const lines = computed(() => props.news.map((name) => describe(name, props.form)));

const box = useTemplateRef<HTMLElement>("box");
const show = () => box.value?.focus();
onMounted(show);
watch(() => props.news, show, { flush: "post" });
</script>
