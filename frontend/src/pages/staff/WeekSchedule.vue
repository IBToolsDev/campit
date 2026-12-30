<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One day of a camp week, with arrows to the day before and the day after. -->
	<section class="flex flex-1 flex-col pt-4" :aria-label="week.title">
		<p v-if="hasTitle" class="mb-2 text-lg-semibold text-ink-gray-9">{{ week.title }}</p>
		<DayPicker v-model="day" :first="week.start_date" :last="week.end_date" />
		<DaySchedule :key="day" v-bind="{ session: week.name, day }" />
	</section>
</template>

<script setup lang="ts">
import { ref } from "vue";

import { getToday } from "@/dates";

import DayPicker from "./DayPicker.vue";
import DaySchedule from "./DaySchedule.vue";
import type { Week } from "./staff";

const props = defineProps<{ week: Week; hasTitle: boolean }>();

/** Today, or the nearest day: someone is on duty from the day before the camp week until every camper has left. */
const day = ref([props.week.start_date, getToday(), props.week.end_date].sort()[1]);
</script>
