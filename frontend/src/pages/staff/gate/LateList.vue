<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Campers whom nobody came for although the day or the camp week is over. -->
	<section
		v-if="stays.length"
		class="mt-5 rounded-5 border-2 border-outline-red-4 px-4 py-3"
		:aria-labelledby="titleId"
	>
		<h2 :id="titleId" class="flex items-center gap-2 text-xl-semibold text-ink-red-8">
			<span class="lucide-clock-alert size-5 shrink-0" aria-hidden="true" />
			{{ title }}
		</h2>
		<p class="mt-1 text-base text-ink-gray-7">{{ about }}</p>
		<ul class="mt-1 divide-y divide-outline-gray-2">
			<li v-for="stay in stays" :key="stay.check_in">
				<button
					type="button"
					class="flex min-h-14 w-full items-center gap-3 py-2 text-start"
					@click="emit('open', stay.name)"
				>
					<span class="min-w-0 flex-1 text-base text-ink-gray-7">
						<span class="block break-words text-lg-medium text-ink-gray-9">
							{{ stay.name }}
						</span>
						{{
							[
								stay.cabin,
								hasSeveralWeeks && stay.session_title,
								__("since {0}", [formatMoment(stay.since)]),
							]
								.filter(Boolean)
								.join(" · ")
						}}
					</span>
					<span
						class="lucide-chevron-right size-5 shrink-0 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</button>
			</li>
		</ul>
		<slot />
	</section>
</template>

<script setup lang="ts">
import { useId } from "vue";

import { formatMoment } from "@/dates";

import { hasSeveralWeeks } from "./gate";
import type { Stay } from "./types";

defineProps<{ title: string; about: string; stays: Stay[] }>();
/** Search for one of them. */
const emit = defineEmits<{ open: [name: string] }>();
const titleId = useId();
</script>
