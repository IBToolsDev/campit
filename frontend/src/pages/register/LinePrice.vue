<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What one camper costs in one camp week, and what comes off. -->
	<p v-if="!hasBill(line)" class="mt-1.5 text-base-medium text-ink-gray-9">
		{{ line.is_free ? __("Free") : __("{0} pays for this.", [line.sponsor!]) }}
	</p>
	<template v-else>
		<dl class="mt-2 space-y-1">
			<AmountRow v-if="line.price" :label="selection || __('Price')" :amount="line.price" />
			<AmountRow
				v-for="extra in line.items.filter(({ amount }) => amount)"
				:key="extra.item"
				:label="extra.item"
				:amount="extra.amount"
			/>
			<AmountRow
				v-if="line.discount"
				:label="getDiscountReason(line)"
				:amount="-line.discount"
			/>
		</dl>
		<p v-if="line.due && WAITING[line.status]" class="mt-2">{{ WAITING[line.status] }}</p>
	</template>
</template>

<script lang="ts">
import { __ } from "@/translate";

import type { Status } from "./types";

/** Nobody pays before the place is theirs. */
export const WAITING: Partial<Record<Status, string>> = {
	Pending: __("Nothing to pay until the camp has said yes."),
	Waitlisted: __("Nothing to pay until you have a place."),
};
</script>

<script setup lang="ts">
import AmountRow from "@/components/AmountRow.vue";

import { getDiscountReason, hasBill, type QuoteLine } from "./quote";

defineProps<{ line: QuoteLine; selection: string | null }>();
</script>
