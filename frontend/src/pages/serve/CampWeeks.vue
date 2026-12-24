<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The camp weeks in which someone serves, and what the camp still needs from them before. -->
	<section aria-labelledby="weeks">
		<h2 id="weeks" class="mb-3 text-xl-semibold text-ink-gray-9">
			{{ __("Your camp weeks") }}
		</h2>
		<ul
			class="divide-y divide-outline-gray-2 rounded-5 border border-outline-gray-3 text-base text-ink-gray-7"
		>
			<li v-for="week in page.weeks" :key="week.registration" class="px-4 py-3">
				<h3 class="break-words text-lg-medium text-ink-gray-9">
					{{ week.session_title }}
				</h3>
				<p>{{ formatDays(week.start_date, week.end_date) }}</p>
				<p class="break-words">{{ week.position }}</p>
			</li>
		</ul>
	</section>

	<section aria-labelledby="to-do">
		<h2 id="to-do" class="mb-3 text-xl-semibold text-ink-gray-9">
			{{ __("Before camp") }}
		</h2>
		<div v-if="page.is_ready" class="flex items-center gap-4">
			<Drawing name="done" class="shrink-0" />
			<p class="text-p-lg text-ink-gray-7">
				<span class="block text-lg-semibold text-ink-gray-9">{{
					__("Everything is done")
				}}</span>
				{{ __("Thank you. The camp has all that it needs from you.") }}
			</p>
		</div>
		<p v-else-if="!page.items.length" class="text-p-lg text-ink-gray-7">
			{{
				__(
					"There is nothing to do yet. Later the camp needs some forms, which then show here."
				)
			}}
		</p>
		<template v-else>
			<p v-if="needsParent(page.items)" class="mb-3 text-p-base text-ink-gray-7">
				{{ __("Please ask a parent or guardian to fill in these forms.") }}
			</p>
			<ul
				class="divide-y divide-outline-gray-2 overflow-hidden rounded-5 border border-outline-gray-3"
			>
				<li v-for="item in page.items" :key="item.key">
					<ItemRow :item="item" :has-weeks="page.weeks.length > 1" />
				</li>
			</ul>
			<p v-if="hasChecks" class="mt-3 text-p-base text-ink-gray-7">
				{{
					__(
						"The camp does the staff checks. When it needs something from you for one, it tells you."
					)
				}}
			</p>
			<ContactLinks v-if="needsCall" v-bind="page.contact" />
		</template>
	</section>
</template>

<script setup lang="ts">
import { computed } from "vue";

import ContactLinks from "@/components/ContactLinks.vue";
import Drawing from "@/components/Drawing.vue";
import { formatDays } from "@/dates";

import ItemRow from "../forms/ItemRow.vue";
import { needsParent } from "../forms/items";
import type { StaffPage } from "./types";

const props = defineProps<{ page: StaffPage }>();

const hasChecks = computed(() => props.page.items.some((item) => item.kind === "Check"));
const needsCall = computed(() => props.page.items.some((item) => item.state === "Call the Camp"));
</script>
