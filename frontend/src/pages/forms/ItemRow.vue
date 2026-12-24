<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One thing to do before camp. One tap opens it. -->
	<component
		:is="route ? RouterLink : 'div'"
		v-bind="route ? { to: route } : {}"
		class="item flex min-h-14 items-center gap-3 px-4 py-3 text-base text-ink-gray-7"
		:class="{ 'hover:bg-surface-gray-1': route }"
	>
		<span class="min-w-0 flex-1 space-y-0.5">
			<span class="block break-words text-lg-medium text-ink-gray-9">{{ item.label }}</span>
			<span
				v-if="hasWeeks && (item.kind === 'Form' || isPayment || item.opens_on)"
				class="block break-words"
			>
				{{ item.session_title }}
			</span>
			<span v-if="item.opens_on" class="block">
				{{ __("Opens on {0}", [formatDay(item.opens_on)]) }}
			</span>
			<span v-else class="flex flex-wrap items-center gap-x-3">
				<StateText :state="item.state" :is-payment="isPayment" />
				<span v-if="item.due_on && item.state !== 'Done'">
					{{ isPayment ? __("Due now") : __("Due {0}", [formatDay(item.due_on)]) }}
				</span>
			</span>
			<span v-if="item.note" class="block whitespace-pre-line break-words text-ink-gray-9">
				{{ item.note }}
			</span>
		</span>
		<span
			v-if="route"
			class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
			aria-hidden="true"
		/>
	</component>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";

import { formatDay } from "@/dates";

import StateText from "./StateText.vue";
import type { Item } from "./types";

const props = defineProps<{ item: Item; hasWeeks: boolean }>();

const isPayment = computed(() => props.item.kind === "Deposit");
const route = computed(() => {
	const { opens, form, registration, person } = props.item;
	if (opens === "form") return `/forms/${form}/${registration}`;
	if (opens === "health") return `/health-form/${person}`;
	if (opens === "account") return "/account";
	return opens === "pickup" ? "/family#pickup" : undefined;
});
</script>

<style>
/* The card would cut the ring off. */
.item:focus-visible {
	outline-offset: -2px;
}
</style>
