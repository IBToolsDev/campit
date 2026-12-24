<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The whole camp at a glance: what needs somebody now, and then the numbers of the day, each with its list. -->
	<PageBody :title="__('Today')">
		<LoadState :resource="today">
			<p class="mt-1 text-base text-ink-gray-7">
				{{ __("As of {0}", [formatMoment(today.data!.at)]) }}
			</p>
			<RedLines v-if="lines.length" :red="lines" @open="open('checks')" />
			<div v-else class="mt-5 flex items-center gap-4 [&_.drawing]:w-20">
				<Drawing class="shrink-0" name="sunrise" />
				<p class="text-p-base text-ink-gray-7">
					<span class="block text-lg-semibold text-ink-gray-9">
						{{ __("Nothing needs you right now") }}
					</span>
					{{
						__(
							"No urgent report is open, nobody is still here who should be home, and every staff check is complete."
						)
					}}
				</p>
			</div>

			<section v-for="group in groups" :key="group.title" class="mt-7">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ group.title }}</h2>
				<div class="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
					<NumberTile
						v-for="number in group.numbers"
						:key="number.key"
						:count="number.count"
						:label="LABELS[number.key]"
						:about="getAbout(number)"
						:is-bad="number.key === 'missed_doses'"
						@open="open(number.key)"
					/>
				</div>
				<p
					v-if="group.keys.includes('campers')"
					class="mt-3 flex gap-2 rounded-5 bg-surface-gray-2 px-4 py-3 text-p-base text-ink-gray-8"
				>
					<span class="lucide-utensils mt-0.5 size-5 shrink-0" aria-hidden="true" />
					{{
						__("For the next meal: {0} at camp, and {1} still to come.", [
							count("campers") + count("staff"),
							count("to_come"),
						])
					}}
				</p>
				<RouterLink
					v-if="group.keys.includes('to_leave') && lateStaff"
					class="mt-3 flex min-h-14 items-center gap-3 rounded-5 border border-outline-gray-3 px-4 py-3 text-base text-ink-gray-8"
					to="/staff/depart"
				>
					<span class="min-w-0 flex-1">
						{{ __("Staff still here after their camp week: {0}", [lateStaff]) }}
					</span>
					<span
						class="lucide-chevron-right size-5 shrink-0 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</RouterLink>
			</section>
		</LoadState>
	</PageBody>
	<ListSheet v-if="list" v-model:open="isListOpen" :list="list" />
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";

import { useRead } from "@/api";
import Drawing from "@/components/Drawing.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import ListSheet from "./today/ListSheet.vue";
import NumberTile from "./today/NumberTile.vue";
import RedLines from "./today/RedLines.vue";
import {
	GROUPS,
	LABELS,
	type CampNumber,
	type NumberKey,
	type Person,
	type Today,
} from "./today/today";
import { useFresh } from "./useFresh";

const today = useRead<Today>("campit.today.get_today");
useFresh(() => today.reload());

const lines = computed(() => today.data!.red.filter((red) => red.kind !== "staff_still_here"));
/** The staff have a quiet line of their own, so that a child is never lost among them. */
const lateStaff = computed(() => getRed("staff_still_here").length);

const getRed = (kind: string) => today.data!.red.find((red) => red.kind === kind)?.rows ?? [];
const find = (key: NumberKey) => today.data!.numbers.find((number) => number.key === key);
const count = (key: NumberKey) => find(key)!.count;

/** A camp without a health center or without payments has no number about it. */
const groups = computed(() =>
	GROUPS.map((group) => ({
		...group,
		numbers: group.keys.map(find).filter((number) => number !== undefined),
	}))
);

/** The camp weeks whose forms are missing, because they are not the ones of today. */
function getAbout(number: CampNumber): string {
	if (number.key !== "forms_missing") return "";
	const titles = new Set((number.rows as Person[]).map((row) => row.session_title));
	return [...titles].join(", ");
}

const opened = ref<NumberKey | "checks">();
const isListOpen = ref(false);
const list = computed(() => {
	if (opened.value !== "checks") return opened.value && find(opened.value);
	const rows = getRed("checks") as Person[];
	return { key: opened.value, count: rows.length, rows };
});

function open(key: NumberKey | "checks") {
	opened.value = key;
	isListOpen.value = true;
}
</script>
