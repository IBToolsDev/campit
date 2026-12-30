<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- "No connection", for as long as it lasts. A screen reader hears it too. -->
	<div role="status">
		<span
			v-if="!isOnline"
			class="inline-flex min-h-8 items-center gap-1.5 whitespace-nowrap rounded-5 bg-surface-red-2 px-2.5 text-base-medium text-ink-red-8"
		>
			<span class="lucide-wifi-off size-4 shrink-0" aria-hidden="true" />
			{{ __("No connection") }}
		</span>
	</div>
</template>

<script setup lang="ts">
import { isOnline } from "@/connection";
</script>
