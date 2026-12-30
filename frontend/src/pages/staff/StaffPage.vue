<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The page of the open tab, or what someone reads who has no job now. -->
	<LoadState :resource="staff">
		<NoJob v-if="!job" />
		<LoadState v-else :resource="{ data: !isWaiting }">
			<!-- Another job, camp week or cabin starts the page anew. -->
			<RouterView :key="JSON.stringify([job, weeks])" />
		</LoadState>
	</LoadState>
</template>

<script setup lang="ts">
import LoadState from "@/components/LoadState.vue";
import { isWaiting } from "@/router";

import NoJob from "./NoJob.vue";
import { job, staff, weeks } from "./staff";
</script>
