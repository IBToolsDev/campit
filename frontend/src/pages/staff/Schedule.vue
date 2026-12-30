<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the counselor does on one day of their camp week. Someone can serve in two at once. -->
	<PageBody :title="__('Schedule')">
		<WeekSchedule
			v-for="week in weeks"
			:key="week.name"
			v-bind="{ week }"
			:has-title="weeks.length > 1"
		/>
	</PageBody>
</template>

<script setup lang="ts">
import PageBody from "@/components/PageBody.vue";

import { weeks } from "./staff";
import WeekSchedule from "./WeekSchedule.vue";
</script>
