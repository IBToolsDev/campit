<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One line of a bill, in a dl: what it is, and how much. -->
	<div class="flex items-baseline justify-between gap-4">
		<dt class="min-w-0 break-words">{{ label }}</dt>
		<dd class="shrink-0 tabular-nums text-ink-gray-9">{{ formatMoney(amount) }}</dd>
	</div>
</template>

<script setup lang="ts">
import { formatMoney } from "@/money";

defineProps<{ label: string; amount: number }>();
</script>
