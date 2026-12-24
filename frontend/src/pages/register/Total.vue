<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the order costs together, what the family pays today, and the way to a lower price. -->
	<section class="space-y-5" :aria-label="__('Total')">
		<dl class="space-y-2 text-base text-ink-gray-7">
			<AmountRow
				class="text-lg-semibold text-ink-gray-9"
				:label="__('Total')"
				:amount="quote.due"
			/>
			<AmountRow
				v-if="quote.credit && sure"
				:label="__('Credit')"
				:amount="-Math.min(quote.credit, sure)"
			/>
			<AmountRow
				v-if="today && today !== quote.due"
				class="text-lg-semibold text-ink-gray-9"
				:label="__('Pay today')"
				:amount="today"
			/>
			<AmountRow
				v-if="quote.mode === 'Pay at Camp' && deposit && !cart.aid"
				:label="__('Deposit, due now')"
				:amount="deposit"
			/>
		</dl>
		<ChoiceField
			v-if="quote.can_pay_deposit && !cart.aid"
			v-model="cart.pay"
			:label="__('How much do you want to pay today?')"
			:choices="[
				{
					value: 'Deposit',
					label: __('Pay the deposit'),
					description: __('{0} today, and the rest later', [
						formatMoney(quote.due_today),
					]),
				},
				{ value: 'Full', label: __('Pay in full'), description: formatMoney(sure) },
			]"
		/>
		<p v-if="cart.aid" class="text-p-lg text-ink-gray-7">
			{{
				__(
					"You pay nothing today. The camp looks at your request and writes to you. Until then it keeps your places."
				)
			}}
		</p>

		<div v-if="quote.due || cart.discount_code || cart.aid">
			<button
				type="button"
				class="min-h-11 text-start text-base-medium text-ink-gray-7 underline underline-offset-4"
				:aria-expanded="isOpen"
				@click="isOpen = !isOpen"
			>
				{{ __("Have a code or need help with the cost?") }}
			</button>
			<div v-if="isOpen" class="mt-3 space-y-5">
				<div class="flex items-end gap-2">
					<!-- Enter must not send the whole order. -->
					<TextInput
						v-model="code"
						class="min-w-0 flex-1"
						maxlength="140"
						autocomplete="off"
						autocapitalize="characters"
						spellcheck="false"
						:label="__('Code')"
						@keydown.enter.prevent="useCode"
					/>
					<Button
						size="lg"
						class="min-h-12 shrink-0"
						:label="cart.discount_code ? __('Remove') : __('Use this code')"
						:loading="isReading"
						@click="useCode"
					/>
				</div>
				<p v-if="codeError" role="alert" class="!mt-2 text-base text-ink-red-7">
					{{ codeError }}
				</p>
				<p
					v-else-if="cart.discount_code"
					role="status"
					class="!mt-2 text-base text-ink-gray-7"
				>
					{{
						isCodeUsed
							? __("The code takes off a part of the price.")
							: __("Another discount takes off more, so the code changes nothing.")
					}}
				</p>
				<PickRow v-model="needsHelp" :label="__('Ask for help with the cost')">
					{{ __("The camp answers you before you pay anything.") }}
				</PickRow>
				<template v-if="cart.aid">
					<TextInput
						v-model="cart.aid.amount"
						type="number"
						inputmode="decimal"
						min="1"
						step="any"
						required
						:label="__('How much help do you need?')"
						:description="__('About how much is fine.')"
						:error="aidError"
					/>
					<Textarea
						v-model="cart.aid.reason"
						:rows="3"
						maxlength="1000"
						:label="__('Is there something that the camp should know?')"
						:description="__('Only the camp office reads this.')"
					/>
				</template>
			</div>
		</div>
	</section>
</template>

<script setup lang="ts">
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, ref } from "vue";

import AmountRow from "@/components/AmountRow.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import PickRow from "@/components/PickRow.vue";
import { formatMoney } from "@/money";

import { cart } from "./cart";
import { getSureDue, type Quote } from "./quote";

const props = defineProps<{
	quote: Quote;
	/** What the family pays by card now. */
	today: number;
	codeError: string;
	aidError: string;
	isReading: boolean;
	readQuote: () => Promise<void>;
}>();

const sure = computed(() => getSureDue(props.quote));
/** Only when it is less than everything. */
const deposit = computed(() => (props.quote.due_today < sure.value ? props.quote.due_today : 0));
const isCodeUsed = computed(() => props.quote.lines.some((line) => line.discount_kind === "Code"));

const isOpen = ref(!!(cart.discount_code || cart.aid));
const code = ref(cart.discount_code || "");

function useCode() {
	const typed = code.value.trim();
	if (cart.discount_code) code.value = "";
	else if (!typed) return;
	cart.discount_code = cart.discount_code ? null : typed;
	props.readQuote();
}

const needsHelp = computed({
	get: () => !!cart.aid,
	set: (needs) => (cart.aid = needs ? { amount: "", reason: "" } : null),
});
</script>
