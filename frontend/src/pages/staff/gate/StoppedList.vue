<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who stays as they were after a tap, and why. -->
	<div v-if="stopped.length" role="alert" class="mt-3 rounded-5 bg-surface-red-2 px-4 py-3">
		<ul class="space-y-1 text-base text-ink-red-8">
			<li v-for="one in stopped" :key="one.name">
				<strong class="font-semibold">{{ one.name }}:</strong> {{ one.why }}
			</li>
		</ul>
	</div>
</template>

<script setup lang="ts">
import type { Stopped } from "./types";

defineProps<{ stopped: Stopped[] }>();
</script>
