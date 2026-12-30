<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What makes up the price of each camper in each camp week, the newest first. -->
	<section :aria-label="__('What it is for')">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("What it is for") }}</h2>
		<ul class="mt-3 divide-y divide-outline-gray-2 border-y border-outline-gray-2">
			<li v-for="lines in charges" :key="lines[0].registration!" class="py-3">
				<h3 class="text-lg-medium text-ink-gray-9">{{ lines[0].title }}</h3>
				<dl class="mt-1 space-y-1 text-base text-ink-gray-7">
					<AmountRow
						v-for="(entry, number) in lines"
						:key="number"
						:label="getLabel(entry)"
						:amount="entry.amount"
					/>
				</dl>
			</li>
		</ul>
	</section>
</template>

<script setup lang="ts">
import { computed } from "vue";

import AmountRow from "@/components/AmountRow.vue";
import { __ } from "@/translate";

import type { Entry } from "./types";

const props = defineProps<{ entries: Entry[] }>();

const charges = computed(() => {
	const all = props.entries.filter((entry) => entry.registration);
	return [...new Set(all.map((entry) => entry.registration))]
		.reverse()
		.map((registration) => all.filter((entry) => entry.registration === registration));
});

const KINDS: Partial<Record<Entry["kind"], string>> = {
	Discount: __("Discount"),
	Aid: __("The camp helps with"),
	Sponsor: __("Paid for you"),
	Adjustment: __("Changed by the camp"),
	Fee: __("Kept after you cancelled"),
};

/** The kind, the name of an extra, or that it is the price itself. */
const getLabel = ({ kind, description, title }: Entry): string =>
	KINDS[kind] || (description === title ? __("Price") : description.replace(`${title}: `, ""));
</script>
