<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the household still has to pay, what it paid, and paying by card. For its Adults, and only when
	     families pay for camp. -->
	<LoadState :resource="read">
		<PageBody :title="__('Your account')">
			<template #top>
				<BackLink to="/" />
			</template>
			<section class="mt-4" :aria-label="__('Still to pay')">
				<p v-if="!account.balance" class="text-xl-medium text-ink-gray-8">
					{{ __("There is nothing to pay. Thank you.") }}
				</p>
				<template v-else>
					<p class="text-base text-ink-gray-7">{{ __("Still to pay") }}</p>
					<p class="text-3xl-semibold tabular-nums text-ink-gray-9">
						{{ formatMoney(account.balance) }}
					</p>
					<p v-if="account.due_on" class="mt-1 text-p-lg text-ink-gray-7">
						{{
							isInParts
								? __("The next payment is {0}, by {1}.", [
										formatMoney(account.pay_now),
										formatDay(account.due_on),
								  ])
								: __("Please pay by {0}.", [formatDay(account.due_on)])
						}}
					</p>
				</template>
				<p v-if="account.credit" class="mt-1 text-p-lg text-ink-gray-7">
					{{
						__(
							"You have a credit of {0}. It counts when you register again. To get it back, please call the camp.",
							[formatMoney(account.credit)]
						)
					}}
				</p>
				<p
					v-if="account.is_on_its_way"
					role="status"
					class="mt-4 rounded-5 bg-surface-gray-2 px-4 py-3 text-p-lg text-ink-gray-8"
				>
					{{
						__(
							"We are waiting for your bank. This can take a few minutes, so please do not pay again."
						)
					}}
				</p>
				<div v-else-if="account.balance && account.can_pay_online" class="mt-4 space-y-2">
					<p v-if="problem" role="alert" class="text-base text-ink-red-7">
						{{ problem }}
					</p>
					<Button
						variant="solid"
						size="lg"
						class="main-action min-h-12 w-full"
						:label="__('Pay {0}', [formatMoney(account.pay_now)])"
						:loading="isPaying && chosen === 'Due'"
						:disabled="isPaying"
						@click="payNow('Due')"
					/>
					<Button
						v-if="isInParts"
						variant="outline"
						size="lg"
						class="min-h-12 w-full"
						:label="__('Pay everything, {0}', [formatMoney(account.balance)])"
						:loading="isPaying && chosen === 'Balance'"
						:disabled="isPaying"
						@click="payNow('Balance')"
					/>
				</div>
				<p v-else-if="account.balance" class="mt-1 text-p-lg text-ink-gray-7">
					{{ __("You pay at camp, or the way that the camp told you.") }}
				</p>
			</section>

			<section v-if="account.payment_plan" class="mt-8">
				<ChoiceField
					v-model="plan"
					:label="__('How do you want to pay?')"
					:choices="PLANS"
					:error="planError"
				/>
			</section>
			<Charges v-if="hasCharges" class="mt-8" :entries="account.entries" />

			<section class="mt-8" :aria-label="__('Payments')">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Payments") }}</h2>
				<p v-if="!account.payments.length" class="mt-1 text-p-lg text-ink-gray-7">
					{{ __("The camp has no payment from you yet.") }}
				</p>
				<template v-else>
					<ul class="mt-3 divide-y divide-outline-gray-2 border-y border-outline-gray-2">
						<li
							v-for="payment in account.payments"
							:key="payment.payment"
							class="py-3 text-base text-ink-gray-7"
						>
							<p class="flex justify-between gap-4 text-lg-medium text-ink-gray-9">
								<span>{{ formatDay(payment.date) }}</span>
								<span class="tabular-nums">{{ formatMoney(payment.amount) }}</span>
							</p>
							<p>
								{{ [payment.method, payment.reference].filter(Boolean).join(" ") }}
							</p>
							<p v-if="payment.refund">
								{{ __("Paid back: {0}", [formatMoney(payment.refund)]) }}
							</p>
						</li>
					</ul>
					<p v-if="account.receipts" class="mt-3 text-base text-ink-gray-7">
						{{ __("Your receipts go to {0}.", [account.receipts]) }}
					</p>
				</template>
				<Button
					v-if="account.entries.length"
					size="lg"
					class="mt-4 min-h-11"
					icon-left="lucide-file-down"
					href="/api/method/campit.account_page.get_statement"
					:label="__('Statement (PDF)')"
				/>
			</section>
		</PageBody>
	</LoadState>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { getErrorText, useChange, useRead } from "@/api";
import { useCheckout } from "@/checkout";
import BackLink from "@/components/BackLink.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { formatDay } from "@/dates";
import { formatMoney } from "@/money";
import { __ } from "@/translate";

import Charges from "./account/Charges.vue";
import type { Account, Plan } from "./account/types";

const read = useRead<Account>("campit.account_page.get_account");
const account = computed(() => read.data!);
const isInParts = computed(() => account.value.pay_now < account.value.balance);
const hasCharges = computed(() => account.value.entries.some((entry) => entry.registration));

const PLANS: { value: Plan; label: string; description: string }[] = [
	{
		value: "Pay in Full",
		label: __("Pay in full"),
		description: __("Everything at once, before camp"),
	},
	{
		value: "Monthly",
		label: __("Monthly"),
		description: __("The same part every month until camp"),
	},
];
const planError = ref("");
const { submit: savePlan } = useChange<null, { payment_plan: Plan }>(
	"campit.account_page.save_payment_plan"
);
const plan = computed({
	get: () => account.value.payment_plan!,
	async set(payment_plan) {
		planError.value = "";
		try {
			await savePlan({ payment_plan });
			toast.success(__("Saved"));
		} catch (error) {
			planError.value = getErrorText(error);
		}
		read.reload();
	},
});

const { isPaying, problem, checkout } = useCheckout();
const { submit: pay } = useChange<{ payment: string }, { amount: "Balance" | "Due" }>(
	"campit.account_page.pay"
);
const chosen = ref<"Balance" | "Due">("Due");

function payNow(amount: "Balance" | "Due") {
	chosen.value = amount;
	checkout(async () => (await pay({ amount }))!.payment, "/account");
}
</script>
