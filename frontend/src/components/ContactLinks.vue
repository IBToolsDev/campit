<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How to call and write to the camp, as links that a phone opens. -->
	<p v-for="address in addresses" :key="address">
		<a
			class="inline-flex min-h-11 max-w-full items-center text-lg-medium text-ink-gray-9 underline underline-offset-4"
			:href="address"
		>
			<bdi class="min-w-0 break-words">{{ address.replace(/^\w+:/, "") }}</bdi>
		</a>
	</p>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ phone: string | null; email: string | null }>();
const addresses = computed(
	() =>
		[props.phone && `tel:${props.phone}`, props.email && `mailto:${props.email}`].filter(
			Boolean
		) as string[]
);
</script>
