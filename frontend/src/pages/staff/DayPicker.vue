<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One day, with arrows to the day before it and the day after it. -->
	<div class="flex items-center justify-between gap-2 rounded-5 bg-surface-gray-2 p-1">
		<Button
			size="lg"
			variant="ghost"
			class="size-11 shrink-0 rtl:-scale-x-100"
			icon="lucide-chevron-left"
			:label="__('The day before')"
			:disabled="day <= first"
			@click="day = addDays(day, -1)"
		/>
		<h2 class="text-center text-lg-semibold text-ink-gray-9" aria-live="polite">
			{{ day === getToday() ? __("Today, {0}", [formatDay(day)]) : formatDay(day) }}
		</h2>
		<Button
			size="lg"
			variant="ghost"
			class="size-11 shrink-0 rtl:-scale-x-100"
			icon="lucide-chevron-right"
			:label="__('The day after')"
			:disabled="day >= last"
			@click="day = addDays(day, 1)"
		/>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { addDays, formatDay, getToday } from "@/dates";

defineProps<{ first: string; last: string }>();
const day = defineModel<string>({ required: true });
</script>
