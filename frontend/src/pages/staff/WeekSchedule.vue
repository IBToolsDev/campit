<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One day of a camp week, with arrows to the day before and the day after. -->
	<section class="flex flex-1 flex-col pt-4" :aria-labelledby="titleId">
		<p v-if="hasTitle" class="mb-2 text-lg-semibold text-ink-gray-9">{{ week.title }}</p>
		<div class="flex items-center justify-between gap-2 rounded-5 bg-surface-gray-2 p-1">
			<Button
				size="lg"
				variant="ghost"
				class="size-11 shrink-0"
				:disabled="!isInWeek(addDays(day, -1))"
				:aria-label="__('Day before')"
				@click="day = addDays(day, -1)"
			>
				<template #icon>
					<span class="lucide-chevron-left size-5 rtl:-scale-x-100" aria-hidden="true" />
				</template>
			</Button>
			<h2
				:id="titleId"
				class="text-center text-lg-semibold text-ink-gray-9"
				aria-live="polite"
			>
				{{ day === getToday() ? __("Today, {0}", [formatDay(day)]) : formatDay(day) }}
			</h2>
			<Button
				size="lg"
				variant="ghost"
				class="size-11 shrink-0"
				:disabled="!isInWeek(addDays(day, 1))"
				:aria-label="__('Day after')"
				@click="day = addDays(day, 1)"
			>
				<template #icon>
					<span
						class="lucide-chevron-right size-5 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</template>
			</Button>
		</div>
		<DaySchedule :key="day" v-bind="{ session: week.name, day }" />
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref, useId } from "vue";

import { addDays, formatDay, getToday } from "@/dates";

import DaySchedule from "./DaySchedule.vue";
import type { Week } from "./staff";

const props = defineProps<{ week: Week; hasTitle: boolean }>();

const titleId = useId();

const { start_date, end_date } = props.week;
const isInWeek = (one: string) => start_date <= one && one <= end_date;
/** Today, or the nearest day: someone is on duty from the day before the camp week until every camper has left. */
const day = ref([start_date, getToday(), end_date].sort()[1]);
</script>
