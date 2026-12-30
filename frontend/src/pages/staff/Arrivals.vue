<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The table of the nurse on the first day, and the way home of each medicine on the last one. -->
	<PageBody :title="__('Arrivals')">
		<LoadState :resource="arrivals">
			<EmptyState
				v-if="!cards.length"
				drawing="backpack"
				:title="__('Nobody is expected now')"
				:body="__('The campers show here on the first day of their camp week.')"
			/>
			<template v-else>
				<TextInput
					v-model="search"
					type="search"
					class="mt-4"
					autocomplete="off"
					:label="__('Find a camper')"
					:description="
						__(
							'Also someone without a medicine, such as when you find one in the bag.'
						)
					"
				/>
				<section
					v-for="group in groups"
					:key="group.title"
					class="mt-6"
					:aria-label="group.title"
				>
					<h2 class="text-xl-semibold text-ink-gray-9">{{ group.title }}</h2>
					<ArrivalCard
						v-for="card in group.cards"
						:key="card.registration"
						:card="card"
						:camper="arrivals.data!.people[card.person]"
						:is-leaving="leaving.includes(card.event)"
						:names="names"
						@changed="arrivals.reload()"
					/>
				</section>
				<p v-if="!groups.length" class="mt-6 text-p-lg text-ink-gray-7">
					{{
						search.trim()
							? __("Nobody of this name is at camp or expected today.")
							: __("No medicine waits for you, and the camp has none.")
					}}
				</p>
			</template>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { computed, ref } from "vue";

import { useRead } from "@/api";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { getToday } from "@/dates";
import { __ } from "@/translate";

import { fits } from "./names";
import ArrivalCard from "./nurse/ArrivalCard.vue";
import { isKept, type Camper, type Card } from "./nurse/nurse";
import { weeks } from "./staff";
import { useFresh } from "./useFresh";

const arrivals = useRead<{ people: Record<string, Camper>; cards: Card[] }>(
	"campit.cmp_health.arrivals.get_arrivals"
);
useFresh(() => arrivals.reload());

const search = ref("");
const cards = computed(() => arrivals.data!.cards);
/** Without a name, only who has a medicine or a question. */
const shown = computed(() => {
	if (search.value.trim())
		return cards.value.filter(({ person }) =>
			fits(arrivals.data!.people[person].name, search.value)
		);
	return cards.value.filter(
		(card) =>
			card.to_accept.length ||
			card.decided.length ||
			card.to_take_over.length ||
			card.changed.length ||
			card.see_nurse
	);
});

/** The camp weeks that end today. */
const leaving = computed(() =>
	weeks.value.filter((week) => week.end_date <= getToday()).map((week) => week.name)
);
/** What is to do comes first. On the last day that is what goes home. */
const groups = computed(() => {
	const isOpen = (card: Card) =>
		!!(card.to_take_over.length || (card.is_here && card.to_accept.length));
	const goesHome = (card: Card) =>
		(card.has_left || leaving.value.includes(card.event)) && card.decided.some(isKept);
	const isKnown = (card: Card) => isOpen(card) || goesHome(card);
	return [
		{ title: __("Waiting for you"), cards: shown.value.filter(isOpen) },
		{
			title: __("Medicines that go home"),
			cards: shown.value.filter((card) => goesHome(card) && !isOpen(card)),
		},
		{
			title: __("Not here yet"),
			cards: shown.value.filter((card) => !card.is_here && !isKnown(card)),
		},
		{
			title: __("At camp"),
			cards: shown.value.filter((card) => card.is_here && !isKnown(card)),
		},
	].filter((group) => group.cards.length);
});

const names = computed(() =>
	[
		...new Set(
			cards.value.flatMap(({ to_accept, decided }) =>
				[...to_accept, ...decided].map((one) => one.medication_name)
			)
		),
	].sort()
);
</script>
