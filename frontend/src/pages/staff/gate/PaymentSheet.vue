<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A Camp Manager records the money that a family brings to the gate. -->
	<AppSheet v-model:open="isOpen" :title="__('Record a payment')">
		<form class="space-y-5" novalidate @submit.prevent="submit">
			<p class="text-p-lg text-ink-gray-7">
				{{ __("{0}: {1} still to pay", [title, formatMoney(owed)]) }}
			</p>
			<p v-if="seen.card_since" class="text-p-base text-ink-amber-8">
				{{
					__(
						"The family began to pay by card at {0}, and that money has not come yet. Ask them before you take more.",
						[formatMoment(seen.card_since)]
					)
				}}
			</p>
			<TextInput
				v-model="amount"
				type="number"
				inputmode="decimal"
				min="0"
				step="any"
				required
				:label="__('Amount')"
				:description="
					more > 0
						? __('{0} more than what is still to pay. It becomes credit.', [
								formatMoney(more),
						  ])
						: undefined
				"
				:error="missing"
				@update:model-value="missing = ''"
			/>
			<ChoiceField v-model="method" :label="__('Method')" :choices="methods" />
			<TextInput
				v-if="method !== CASH"
				v-model="reference"
				maxlength="140"
				autocomplete="off"
				:label="__('Check or Reference Number')"
			/>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<div class="space-y-2">
				<Button
					type="submit"
					variant="solid"
					size="lg"
					class="main-action min-h-12 w-full"
					:loading="isSending"
					:label="__('Record Payment')"
				/>
				<Button
					size="lg"
					variant="ghost"
					class="min-h-11 w-full"
					:label="__('Go back')"
					@click="isOpen = false"
				/>
			</div>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, TextInput, toast } from "frappe-ui";
import { computed, ref, watch } from "vue";

import { getErrorText, post } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { formatMoment } from "@/dates";
import { formatMoney } from "@/money";
import { __ } from "@/translate";

import type { Account } from "./types";

const props = defineProps<{ title: string; account?: Account }>();
const emit = defineEmits<{ changed: [] }>();
const isOpen = defineModel<boolean>("open", { required: true });

const CASH = "Cash";
const methods = [
	{ value: CASH, label: __("Cash") },
	{ value: "Check", label: __("Check") },
	{ value: "Bank Transfer", label: __("Bank Transfer") },
	{ value: "Other", label: __("Other") },
];

/** What the card said when the sheet opened. It stays, so that a second try after a lost answer stores nothing. */
const seen = ref<Account>({ household: "", balance: 0, card_since: null });
const owed = computed(() => seen.value.balance);
const amount = ref<string | number>("");
const method = ref(CASH);
const reference = ref("");
const missing = ref("");
const problem = ref("");
const isSending = ref(false);
/** In cents, because 0.3 - 0.1 is not 0.2 here. */
const more = computed(() => Math.round((Number(amount.value) - owed.value) * 100) / 100);

watch(isOpen, (open) => {
	if (!open) {
		// The card may be old after a problem.
		if (problem.value) emit("changed");
		return;
	}
	seen.value = props.account!;
	amount.value = String(owed.value);
	method.value = CASH;
	reference.value = missing.value = problem.value = "";
});

async function submit() {
	problem.value = "";
	missing.value = Number(amount.value) > 0 ? "" : __("Enter an amount above 0.");
	if (missing.value || isSending.value) return;
	isSending.value = true;
	try {
		await post("campit.arrive.record_payment", {
			household: seen.value.household,
			amount: Number(amount.value),
			payment_method: method.value,
			seen_balance: owed.value,
			transaction_reference: method.value === CASH ? null : reference.value,
		});
		toast.success(__("Payment recorded: {0}", [formatMoney(Number(amount.value))]));
		isOpen.value = false;
		emit("changed");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
