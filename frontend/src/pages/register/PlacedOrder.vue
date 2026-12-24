<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Done, when families pay for camp: what is sure, what is paid, and what a place still waits for. The card
	     page leads back here, so everything comes from the server. -->
	<LoadState :resource="order">
		<PageBody :title="title" class="!pb-0">
			<template #top>
				<Drawing :name="DRAWINGS[state]" class="mb-4 self-start" />
			</template>

			<p v-if="lead" class="mt-2 text-p-lg text-ink-gray-7" role="status">{{ lead }}</p>
			<section v-for="lines in people" :key="lines[0].attendee" class="mt-6">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ lines[0].attendee_name }}</h2>
				<ul class="mt-2 divide-y divide-outline-gray-2 border-y border-outline-gray-2">
					<li
						v-for="line in lines"
						:key="line.name"
						class="py-3 text-base text-ink-gray-7"
					>
						<p class="text-lg-medium text-ink-gray-9">{{ line.session_title }}</p>
						<p>{{ formatDays(line.start_date, line.end_date) }}</p>
						<StatusText class="mt-1" v-bind="getWords(line)" />
						<p v-if="line.sponsor">{{ __("{0} pays for this.", [line.sponsor]) }}</p>
					</li>
				</ul>
			</section>

			<dl
				v-if="state !== 'coming' && (data.paid || data.still_to_pay)"
				class="mt-6 space-y-2 text-lg text-ink-gray-7"
			>
				<AmountRow v-if="data.paid" :label="__('Paid')" :amount="data.paid" />
				<AmountRow
					v-if="data.still_to_pay"
					:label="__('Still to pay')"
					:amount="data.still_to_pay"
				/>
			</dl>
			<p
				v-if="state === 'in' && data.still_to_pay && data.due_on"
				class="mt-1 text-base text-ink-gray-7"
			>
				{{
					data.is_due_now
						? getDueNow(data)
						: __("The next payment is due by {0}.", [formatDay(data.due_on)])
				}}
				<template v-if="!data.can_pay_online">
					{{ __("You pay at camp, or the way that the camp told you.") }}
				</template>
			</p>

			<section class="space-y-3 py-6 text-p-lg text-ink-gray-7">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ __("What comes next") }}</h2>
				<p v-for="status in waiting" :key="status">
					<StatusText v-bind="STATUSES[status]" /><br />{{ NEXT[status] }}
					{{ WAITING[status] }}
				</p>
				<p v-for="line in notes" :key="line.name" class="whitespace-pre-line">
					<span class="text-lg-medium text-ink-gray-9">{{ line.session_title }}</span
					><br />{{ line.confirmation_text }}
				</p>
				<p v-if="has('Confirmed')">
					{{ __("You find each camp week on Home, with the pass for the first day.") }}
				</p>
				<p v-if="data.has_account">
					<RouterLink
						to="/account"
						class="inline-flex min-h-11 items-center text-lg-medium text-ink-gray-9 underline underline-offset-4"
					>
						{{ __("Your account") }}
					</RouterLink>
				</p>
				<a
					v-if="data.give_url"
					:href="data.give_url"
					target="_blank"
					rel="noopener"
					class="inline-flex min-h-11 items-center gap-2 text-lg-medium text-ink-gray-9 underline underline-offset-4"
				>
					{{ __("Help another camper come to camp") }}
					<span class="lucide-external-link size-4" aria-hidden="true" />
				</a>
			</section>

			<BottomAction>
				<p
					v-if="problem || leaving.error"
					role="alert"
					class="pb-3 text-base text-ink-red-7"
				>
					{{ problem || getErrorText(leaving.error) }}
				</p>
				<Button
					v-if="state !== 'held' || !data.payment"
					variant="solid"
					size="lg"
					class="main-action min-h-12 w-full"
					:route="state === 'lost' ? '/register' : '/'"
					:label="state === 'lost' ? __('Register again') : __('Go to Home')"
				/>
				<Button
					v-if="data.payment && ['held', 'in'].includes(state)"
					:variant="state === 'held' ? 'solid' : 'outline'"
					size="lg"
					class="min-h-12 w-full"
					:class="state === 'held' ? 'main-action' : 'mt-2'"
					:label="__('Pay {0}', [formatMoney(data.payment.amount)])"
					:loading="isPaying"
					@click="pay"
				/>
				<Button
					v-if="state === 'held' && data.can_give_up"
					variant="ghost"
					size="lg"
					class="mt-1 min-h-11 w-full"
					:label="__('Give up these places')"
					:loading="leaving.loading"
					@click="giveUp"
				/>
			</BottomAction>
		</PageBody>
	</LoadState>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed } from "vue";

import { getErrorText, useChange, useRead } from "@/api";
import { useCheckout, useLookAgain } from "@/checkout";
import AmountRow from "@/components/AmountRow.vue";
import BottomAction from "@/components/BottomAction.vue";
import Drawing from "@/components/Drawing.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText, { NEXT, STATUSES } from "@/components/StatusText.vue";
import { formatDay, formatDays, formatMoment } from "@/dates";
import { formatMoney, getDueNow } from "@/money";
import { __ } from "@/translate";

import { emptyCart } from "./cart";
import { WAITING } from "./LinePrice.vue";
import type { PlacedOrder, PlacedRegistration, Status } from "./types";

const props = defineProps<{ orderKey: string }>();
// The order is in.
emptyCart();

const order = useRead<PlacedOrder>("campit.account_page.get_placed_order", {
	order_key: props.orderKey,
});
const data = computed(() => order.data!);

const getStatus = (line: PlacedRegistration) => (line.hold_expires_on ? "Held" : line.status);
const has = (status: Status) =>
	data.value.registrations.some((line) => getStatus(line) === status);

/** Whether the money is on its way, a place waits for it, everything is lost, or the order is in. */
const state = computed(() => {
	const { is_on_its_way, registrations } = data.value;
	if (is_on_its_way) return "coming";
	if (registrations.some((line) => line.hold_expires_on)) return "held";
	return registrations.every((line) => line.status === "Cancelled") ? "lost" : "in";
});
const getWords = (line: PlacedRegistration) =>
	state.value === "coming" && line.hold_expires_on
		? { ...STATUSES.Held, label: __("Your payment is on its way") }
		: STATUSES[getStatus(line)];
const DRAWINGS = { coming: "campfire", held: "tent", lost: "signpost", in: "done" } as const;

const title = computed(() => {
	if (state.value === "coming") return __("We are waiting for your bank");
	if (state.value === "held") return __("Your places are not paid yet");
	if (state.value === "lost") return __("These places are free again");
	if (has("Confirmed")) return __("You are registered");
	return has("Pending") ? __("The camp has your registration") : __("You are on the waitlist");
});

const lead = computed(() => {
	if (state.value === "coming")
		return __(
			"This can take a few minutes. We keep your places, and write to you when it is done."
		);
	if (state.value === "held") {
		const holds = data.value.registrations.map((line) => line.hold_expires_on).filter(Boolean);
		return __(
			"We keep them until {0}. If your card did not work, try again, or use another card.",
			[formatMoment(holds.sort()[0]!)]
		);
	}
	if (data.value.is_refund_due)
		return __(
			"A place is cancelled, and your money for it is credit on your account. To get it back, please call the camp."
		);
	return state.value === "lost" ? __("You owe nothing for them.") : "";
});

const people = computed(() => {
	const { registrations } = data.value;
	return [...new Set(registrations.map((line) => line.attendee))].map((person) =>
		registrations.filter((line) => line.attendee === person)
	);
});
const waiting = computed(() => (["Pending", "Waitlisted"] as const).filter(has));
const notes = computed(() => data.value.registrations.filter((line) => line.confirmation_text));

useLookAgain(
	() => !!order.data?.is_on_its_way,
	() => order.reload()
);
const { isPaying, problem, checkout } = useCheckout();

const { submit: makePayment } = useChange<{ payment: string }, { order_key: string }>(
	"campit.account_page.pay_order"
);
/** Nothing waits for a card yet when the office let them in later. */
const pay = () =>
	checkout(
		async () =>
			data.value.payment!.name ||
			(await makePayment({ order_key: props.orderKey }))!.payment,
		`/register/done?order=${props.orderKey}`
	);

const leaving = useChange<null, { payment: string }>("campit.checkout.cancel_checkout");
async function giveUp() {
	await leaving.submit({ payment: data.value.payment!.name! }).catch(() => null);
	order.reload();
}
</script>
