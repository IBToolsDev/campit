<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One number of the day. It opens its list, unless it is zero. -->
	<component
		:is="count ? 'button' : 'div'"
		:type="count ? 'button' : undefined"
		class="flex min-h-20 flex-col items-start rounded-5 border px-4 py-3 text-start"
		:class="isAlarm ? 'border-outline-red-4' : 'border-outline-gray-3'"
		@click="count && emit('open')"
	>
		<span
			class="flex w-full items-center justify-between text-3xl-semibold tabular-nums"
			:class="isAlarm ? 'text-ink-red-8' : count ? 'text-ink-gray-9' : 'text-ink-gray-6'"
		>
			{{ count }}
			<span
				v-if="count"
				class="size-5"
				:class="
					isAlarm
						? 'lucide-triangle-alert'
						: 'lucide-chevron-right text-ink-gray-6 rtl:-scale-x-100'
				"
				aria-hidden="true"
			/>
		</span>
		<span class="mt-1 text-base" :class="count ? 'text-ink-gray-8' : 'text-ink-gray-6'">
			{{ label }}
		</span>
		<span v-if="about" class="text-base text-ink-gray-6">{{ about }}</span>
	</component>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
	count: number;
	label: string;
	about?: string;
	/** Whether somebody has to do something about it now. */
	isBad?: boolean;
}>();
const emit = defineEmits<{ open: [] }>();
const isAlarm = computed(() => props.isBad && props.count > 0);
</script>
