<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="__('Is everything right?')"
		:step="step"
		:steps="steps"
		:back="back"
		:action="action"
		:problem="problem || priceProblem"
		:is-busy="isSending || isReading || isPaying"
		:busy-text="isReading ? __('Adding up...') : __('Registering...')"
		@next="priceProblem ? lookAgain() : send()"
	>
		<section v-for="one in people" :key="one.name">
			<div class="flex items-center justify-between gap-3">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ one.full_name }}</h2>
				<RouterLink
					to="/register/sessions"
					class="inline-flex min-h-11 items-center text-base-medium text-ink-gray-7 underline underline-offset-4"
					:aria-label="__('Change the camp weeks of {0}', [one.first_name])"
				>
					{{ __("Change") }}
				</RouterLink>
			</div>
			<ul class="divide-y divide-outline-gray-2 border-y border-outline-gray-2">
				<li
					v-for="line in lines.filter(({ attendee }) => attendee === one.name)"
					:key="line.session"
					class="py-4 text-base text-ink-gray-7"
				>
					<p class="text-lg-medium text-ink-gray-9">{{ line.place.title }}</p>
					<p>{{ formatDays(line.place.start_date, line.place.end_date) }}</p>
					<p v-if="getChoices(line).length">{{ getChoices(line).join(", ") }}</p>
					<p v-if="register.group?.session === line.session">
						{{
							register.group.travels_together
								? __("Travels home with {0}", [register.group.organization])
								: __("With {0}", [register.group.organization])
						}}
					</p>
					<StatusText class="mt-1.5" v-bind="getExpected(line)" />
					<LinePrice
						v-if="getQuoted(line)"
						:line="getQuoted(line)!"
						:selection="line.selection"
					/>
					<div
						v-if="getRefusal(line)"
						class="refusal mt-3 rounded-5 border border-outline-red-3 p-3 text-ink-gray-8"
						role="alert"
					>
						<p>{{ getRefusal(line)!.message }}</p>
						<Button
							size="lg"
							class="mt-2 min-h-11"
							:label="__('Fix it')"
							@click="mend(getRefusal(line)!)"
						/>
					</div>
				</li>
			</ul>
			<!-- Register Again leaves the questions out when nothing is open. So the family reads them here. -->
			<template v-if="getAgain(register, one.name) && getRows(one).length">
				<div class="mt-3 flex items-center justify-between gap-3">
					<h3 class="text-lg-semibold text-ink-gray-9">{{ __("Your answers") }}</h3>
					<RouterLink
						:to="`/register/questions/${one.name}`"
						class="inline-flex min-h-11 items-center text-base-medium text-ink-gray-7 underline underline-offset-4"
						:aria-label="__('Change the answers about {0}', [one.first_name])"
					>
						{{ __("Change") }}
					</RouterLink>
				</div>
				<AnswerList :rows="getRows(one)" />
			</template>
		</section>
		<YourDetails v-if="cart.again" />
		<Total
			v-if="quote?.lines.some(hasBill)"
			:quote="quote"
			:today="today"
			:code-error="codeError"
			:aid-error="aidError"
			:is-reading="isReading"
			:read-quote="readQuote"
		/>
	</StepPage>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, nextTick, ref } from "vue";
import { useRouter } from "vue-router";

import { useCheckout } from "@/checkout";
import StatusText, { STATUSES } from "@/components/StatusText.vue";
import StepPage from "@/components/StepPage.vue";
import { formatDays } from "@/dates";
import AnswerList from "@/forms/AnswerList.vue";
import { getRows as getAnswerRows, type AnswerRow } from "@/forms/lastTime";
import { formatMoney, isPaid } from "@/money";
import { __ } from "@/translate";

import {
	asksRoommate,
	cart,
	getAgain,
	getForms,
	getLast,
	getLines,
	isAboutQuestions,
	refusals,
	type Line,
	type LineRefusal,
} from "./cart";
import LinePrice from "./LinePrice.vue";
import { LOST, placeOrder } from "./order";
import { getSureDue, hasBill, useQuote } from "./quote";
import Total from "./Total.vue";
import { getRoommateQuestion, type Order, type Person, type Step } from "./types";
import YourDetails from "./YourDetails.vue";

const props = defineProps<Step>();
const router = useRouter();
const isSending = ref(false);
const problem = ref("");

const lines = computed(() => getLines(props.register));
const people = computed(() =>
	[...props.register.children, ...props.register.people].filter((one) =>
		lines.value.some((line) => line.attendee === one.name)
	)
);

// A free camp asks for no price, and `quote` stays empty.
const {
	quote,
	isReading,
	problem: priceProblem,
	codeError,
	today,
	readQuote,
} = useQuote(() => props.register);
if (isPaid) readQuote();
const { isPaying, checkout } = useCheckout();
const aidError = ref("");

const getQuoted = (line: Line) =>
	quote.value?.lines.find(
		({ attendee, session }) => attendee === line.attendee && session === line.session
	);

/** What the camper comes as, and the extras. What has a price stands beside it. */
function getChoices(line: Line): (string | null)[] {
	const quoted = getQuoted(line);
	const priced =
		quoted && hasBill(quoted)
			? quoted.items.filter(({ amount }) => amount).map(({ item }) => item)
			: [];
	const selection = quoted?.price && hasBill(quoted) ? null : line.selection;
	return [selection, ...line.items.filter((item) => !priced.includes(item))].filter(Boolean);
}

/** Everything that the questions of *person* ask, with what they stand at now. */
function getRows({ name, first_name }: Person): AnswerRow[] {
	const mine = lines.value.filter(({ attendee }) => attendee === name);
	const rows = getForms(props.register, name).flatMap((form) => {
		const answers = cart.answers[name]?.[form.name] || {};
		return getAnswerRows(form.questions, answers, getLast(props.register, name, form.name));
	});
	for (const { place, items } of mine.filter((line) => line.place.items.length))
		rows.push({
			name: place.name,
			label: __("Extras for {0}", [place.title]),
			text: items.join(", ") || __("None"),
		});
	if (mine.some(({ place }) => asksRoommate(place)))
		rows.push({
			name: "roommate",
			label: getRoommateQuestion(props.register, name, first_name),
			text: cart.roommates[name]?.trim() || __("No answer"),
		});
	return rows;
}

/** What the button does. */
const action = computed(() => {
	if (priceProblem.value) return __("Look again");
	if (cart.aid) return __("Ask the camp");
	if (today.value) return __("Pay {0}", [formatMoney(today.value)]);
	const paysAtCamp = quote.value?.mode === "Pay at Camp" && getSureDue(quote.value);
	return paysAtCamp ? __("Register, pay at camp") : __("Register now");
});

/** What the family can expect. The server decides when it takes the order. */
function getExpected(line: Line) {
	const priced = getQuoted(line);
	if (priced?.status === "Confirmed" && priced.due) {
		if (cart.aid)
			return { ...STATUSES.Pending, label: __("Waits for the answer of the camp") };
		if (today.value) return { ...STATUSES.Confirmed, label: __("Confirmed after you pay") };
	}
	const choice = props.register.choices[line.attendee][line.session];
	const isFull = line.selection
		? choice.full_selections.includes(line.selection)
		: choice.state === "Waitlist";
	if (isFull) return { ...STATUSES.Waitlisted, label: __("Goes on the waitlist") };
	if (choice.needs_approval)
		return { ...STATUSES.Pending, label: __("The camp looks at it first") };
	// Another family, or the next line of this one, can take the last place first.
	if (choice.state === "Few left")
		return { ...STATUSES.Confirmed, label: __("Confirmed if a place is still free") };
	return { ...STATUSES.Confirmed, label: __("Confirmed at once") };
}

const getRefusal = (line: Line) =>
	refusals.value.find(
		({ attendee, session }) => attendee === line.attendee && session === line.session
	);

async function send() {
	problem.value = "";
	aidError.value =
		cart.aid && !(Number(cart.aid.amount) > 0) ? __("Enter an amount above 0.") : "";
	if (aidError.value) {
		await nextTick();
		return document.querySelector<HTMLElement>("main [aria-invalid=true]")?.focus();
	}
	isSending.value = true;
	const answer = await placeOrder(props.register, quote.value?.due);
	if (typeof answer !== "string") return finish(answer);
	isSending.value = false;
	problem.value = answer;
	// The group may be closed, and then its code leaves the cart.
	if (cart.join_code) await props.reload();
	// The price may be another one now. After a lost connection the order may be in, and has no price any more.
	if (quote.value && answer && answer !== LOST) await readQuote();
	await nextTick();
	document.querySelector(".refusal")?.scrollIntoView({ block: "center" });
}

/** Everybody is registered: on to the card page when something is to pay now, or else to Done. */
async function finish(order: Order) {
	if (!isPaid) {
		cart.registrations = order.registrations;
		return router.replace("/register/done");
	}
	const done = `/register/done?order=${order.order_key}`;
	if (order.payment) await checkout(async () => order.payment!, done);
	// Only when the card page did not open. Done has the way to try again.
	if (!isPaying.value) router.replace(done);
}

/** Read everything again after the price could not be read. A camp week can have closed. */
async function lookAgain() {
	await props.reload();
	await nextTick();
	if (cart.lines.length) readQuote();
}

/** To the place where the family can change what was refused, with what the server says now. */
async function mend(refusal: LineRefusal) {
	await props.reload();
	if (isAboutQuestions(refusal)) return router.push(`/register/questions/${refusal.attendee}`);
	router.push(cart.people.length ? "/register/sessions" : "/register");
}
</script>
