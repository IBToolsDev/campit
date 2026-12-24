<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The day code of a day camp, large enough to read out at the gate. -->
	<div class="rounded-5 bg-surface-gray-2 px-4 py-3">
		<p class="text-base text-ink-gray-7">{{ __("Pickup code for today") }}</p>
		<p class="font-mono text-2xl-semibold tracking-[0.2em] text-ink-gray-9">{{ code }}</p>
		<p class="mt-1 text-base text-ink-gray-7">
			{{ __("Say it at the gate, so that the camp finds your family faster.") }}
		</p>
	</div>
</template>

<script setup lang="ts">
defineProps<{ code: string }>();
</script>
