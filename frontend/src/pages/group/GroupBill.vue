<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the church pays for its campers together. No family's own amount shows here. -->
	<section :aria-label="__('What your group pays')">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("What your group pays") }}</h2>
		<p class="mt-1 text-p-lg text-ink-gray-7">
			{{ __("{0} pays for its campers. The families pay nothing.", [organization]) }}
		</p>
		<dl class="mt-3 space-y-1 text-lg text-ink-gray-7">
			<AmountRow :label="__('Total')" :amount="account.total" />
			<AmountRow v-if="account.paid" :label="__('Paid')" :amount="account.paid" />
			<AmountRow
				class="text-lg-semibold text-ink-gray-9"
				:label="__('Still to pay')"
				:amount="account.still_to_pay"
			/>
		</dl>
		<p v-if="account.due_on" class="mt-1 text-base text-ink-gray-7">
			{{
				account.is_due_now ? __("Due now") : __("Due by {0}", [formatDay(account.due_on)])
			}}
		</p>
		<OnItsWay v-if="account.is_on_its_way" class="mt-3" @look="emit('changed')" />
		<template v-else-if="account.still_to_pay && account.can_pay_online">
			<p v-if="problem" role="alert" class="mt-3 text-base text-ink-red-7">{{ problem }}</p>
			<Button
				variant="solid"
				size="lg"
				class="main-action mt-3 min-h-12"
				:label="__('Pay {0}', [formatMoney(account.still_to_pay)])"
				:loading="isPaying"
				@click="pay"
			/>
		</template>
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { useChange } from "@/api";
import { useCheckout } from "@/checkout";
import AmountRow from "@/components/AmountRow.vue";
import OnItsWay from "@/components/OnItsWay.vue";
import { formatDay } from "@/dates";
import { formatMoney } from "@/money";

import type { GroupAccount } from "./types";

const props = defineProps<{ group: string; organization: string; account: GroupAccount }>();
const emit = defineEmits<{ changed: [] }>();

const { isPaying, problem, checkout } = useCheckout();
const { submit } = useChange<{ payment: string }, { group: string }>(
	"campit.account_page.pay_for_group"
);

const pay = () =>
	checkout(async () => (await submit({ group: props.group }))!.payment, `/group/${props.group}`);
</script>
