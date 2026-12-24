<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the family still has to pay for all its campers together, and the way to its account. -->
	<section
		class="mt-5 flex items-center justify-between gap-4 rounded-5 bg-surface-gray-2 px-4 py-3 text-base text-ink-gray-7"
		:aria-label="__('Your account')"
	>
		<p class="min-w-0">
			<span class="block text-lg-semibold text-ink-gray-9">
				{{
					account.balance
						? __("Still to pay: {0}", [formatMoney(account.balance)])
						: __("Credit: {0}", [formatMoney(account.credit)])
				}}
			</span>
			<span v-if="account.due_on" class="block">
				{{
					account.is_due_now
						? getDueNow(account)
						: account.pay_now < account.balance
						? __("{0} by {1}", [
								formatMoney(account.pay_now),
								formatDay(account.due_on),
						  ])
						: __("Please pay by {0}.", [formatDay(account.due_on)])
				}}
			</span>
		</p>
		<Button
			size="lg"
			class="min-h-11 shrink-0"
			:class="{ 'main-action': account.asks_to_pay }"
			:variant="account.asks_to_pay ? 'solid' : 'outline'"
			route="/account"
			:label="account.asks_to_pay ? __('Pay') : __('Your account')"
		/>
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { formatDay } from "@/dates";
import { formatMoney, getDueNow } from "@/money";

import type { AccountLine } from "./types";

defineProps<{ account: AccountLine }>();
</script>
