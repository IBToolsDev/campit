<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One thing to know about someone, with its sign in front. -->
	<p class="mt-1 flex items-start gap-1.5" :class="INK[tone]">
		<span class="mt-0.5 size-4 shrink-0" :class="icon" aria-hidden="true" />
		<span class="min-w-0"><slot /></span>
	</p>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ icon: string; tone?: keyof typeof INK }>(), { tone: "gray" });

const INK = {
	gray: "text-ink-gray-8",
	green: "text-ink-green-8",
	amber: "text-ink-amber-8",
	red: "text-ink-red-8",
};
</script>
