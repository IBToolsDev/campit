<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who of a household, a group or the staff can come in, and what the gate has to say to them. -->
	<CardFrame :title="card.title" :about="about" :is-closed="isClosed">
		<p v-if="card.code" class="mt-1 text-base text-ink-gray-7">
			{{ __("Pickup code for today") }}:
			<span class="font-mono text-lg-semibold tracking-widest text-ink-gray-9">{{
				card.code
			}}</span>
		</p>
		<!-- Above the list, whose end can be under the buttons of the card. -->
		<div
			v-if="card.account"
			class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-outline-gray-2 pb-3"
		>
			<p class="min-w-0 flex-1 text-base text-ink-gray-7">
				{{ __("Still to pay") }}
				<span class="block text-lg-semibold tabular-nums text-ink-gray-9">
					{{ formatMoney(card.account.balance) }}
				</span>
			</p>
			<Button
				size="lg"
				variant="outline"
				class="min-h-11 shrink-0"
				:label="__('Record Payment')"
				@click="isPaying = true"
			/>
		</div>
		<ul class="divide-y divide-outline-gray-2">
			<PersonRow
				v-for="person in card.people"
				:key="person.registration"
				:person="person"
				needs-cabin
			>
				<NoteLine v-if="person.here" icon="lucide-circle-check" tone="green">
					{{ getHere(person.here) }}
				</NoteLine>
				<NoteLine v-else-if="person.why" icon="lucide-octagon-alert" tone="red">
					{{ person.why }}
				</NoteLine>
				<NoteLine v-if="person.stays_from && !person.here" icon="lucide-repeat">
					{{ __("Stays from {0}", [person.stays_from]) }}
				</NoteLine>
				<NoteLine v-if="person.missing.length" icon="lucide-circle-alert" tone="amber">
					{{ __("Still missing:") }}
					<span v-for="label in person.missing" :key="label" class="block">{{
						label
					}}</span>
				</NoteLine>
				<NoteLine v-if="person.nurse" icon="lucide-stethoscope">
					{{ person.nurse }}
				</NoteLine>
				<Button
					v-if="person.can_confirm"
					size="lg"
					variant="outline"
					class="mt-2 min-h-11"
					:loading="busy === person.registration"
					:label="__('Confirm This Place')"
					@click="confirm(person)"
				/>
				<template #side>
					<UndoButton
						v-if="person.here?.can_undo && !person.here.other_week"
						:title="__('Undo the arrival of {0}', [person.name])"
						:check-in="person.here.check_in"
						status="On Site"
						@undone="emit('changed', false)"
					/>
					<Button
						v-else-if="ready.length > 1 && !person.why"
						size="lg"
						variant="outline"
						class="min-h-11 shrink-0"
						:loading="busy === person.registration"
						:aria-label="__('Check in {0}', [person.name])"
						@click="tap([person], person.registration)"
					>
						{{ __("Check In") }}
					</Button>
				</template>
			</PersonRow>
		</ul>

		<PaymentSheet
			v-model:open="isPaying"
			:title="card.title"
			:account="card.account"
			@changed="emit('changed', false)"
		/>

		<StoppedList :stopped="stopped" />
		<p v-if="problem" role="alert" class="mt-3 text-base text-ink-red-7">{{ problem }}</p>
		<div v-if="ready.length || overridable.length" class="gate-actions">
			<Button
				v-if="ready.length"
				size="lg"
				variant="solid"
				class="main-action min-h-12 w-full"
				:loading="busy === ALL"
				:label="allLabel"
				@click="tap(ready, ALL)"
			/>
			<Button
				v-if="overridable.length"
				size="lg"
				variant="outline"
				class="min-h-12 w-full"
				:label="__('Check In Anyway')"
				@click="askWhy"
			/>
		</div>

		<p v-if="isStopped && !isManager" class="mb-1 mt-3 text-base text-ink-gray-7">
			{{ __("If somebody can't come in yet, call the director.") }}
		</p>

		<ReasonSheet
			v-model:open="isAsking"
			:title="__('Check in anyway?')"
			:action="__('Check In Anyway')"
			:is-disabled="!Object.values(ticks).some(Boolean)"
			:send="checkInAnyway"
		>
			<div class="space-y-2">
				<PickRow
					v-for="person in overridable"
					:key="person.registration"
					v-model="ticks[person.registration]"
					:label="person.name"
				>
					{{ person.why }}
				</PickRow>
			</div>
			<p class="text-base text-ink-gray-7">
				{{ __("What is missing stays on the list. Your name is stored with the reason.") }}
			</p>
		</ReasonSheet>
	</CardFrame>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { computed, reactive, ref } from "vue";

import { getErrorText, post } from "@/api";
import PickRow from "@/components/PickRow.vue";
import { formatMoment } from "@/dates";
import { formatMoney } from "@/money";
import { __ } from "@/translate";

import CardFrame from "./CardFrame.vue";
import { isManager, joinNames, useCheckIn } from "./gate";
import NoteLine from "./NoteLine.vue";
import PaymentSheet from "./PaymentSheet.vue";
import PersonRow from "./PersonRow.vue";
import ReasonSheet from "./ReasonSheet.vue";
import StoppedList from "./StoppedList.vue";
import type { Arrival, ArrivalCard, Stopped } from "./types";
import UndoButton from "./UndoButton.vue";

const props = withDefaults(defineProps<{ card: ArrivalCard; isClosed?: boolean }>(), {
	isClosed: undefined,
});
const emit = defineEmits<{
	/** With true when nobody of this family is left to do. */
	changed: [isDone: boolean];
}>();

const ALL = "all";
const ready = computed(() => props.card.people.filter((person) => !person.why));
const overridable = computed(() => props.card.people.filter((person) => person.can_override));
const isStopped = computed(() => props.card.people.some((person) => person.why && !person.here));
const about = computed(() => {
	if (props.card.kind === "household") return null;
	const here = props.card.people.filter((person) => person.here).length;
	return __("{0} here, {1} still to come", [here, props.card.people.length - here]);
});
const getHere = ({ since, other_week }: NonNullable<Arrival["here"]>): string =>
	other_week
		? __("Here with {0} since {1}", [other_week, formatMoment(since)])
		: __("Here since {0}", [formatMoment(since)]);
const allLabel = computed(() => {
	if (ready.value.length === 1) return __("Check In {0}", [ready.value[0].first_name]);
	return props.card.kind === "group"
		? __("Check In Group ({0})", [ready.value.length])
		: __("Check In All ({0})", [ready.value.length]);
});

/** Which button waits for the server. */
const busy = ref("");
const problem = ref("");
const stopped = ref<Stopped[]>([]);
const isAsking = ref(false);
const isPaying = ref(false);
const ticks = reactive<Record<string, boolean>>({});
const checkIn = useCheckIn();

async function send(people: Arrival[], reason?: string) {
	const answer = await checkIn(
		people.map((person) => person.registration),
		reason
	);
	stopped.value = answer.stopped;
	const arrived = answer.arrived.map((one) => one.registration);
	if (arrived.length)
		toast.success(__("Checked in: {0}", [joinNames(answer.arrived.map((one) => one.name))]));
	emit(
		"changed",
		props.card.people.every((person) => person.here || arrived.includes(person.registration))
	);
}

/** One tap at a time. A tap that failed says so, and the button stays for the next try. */
async function work(button: string, change: () => Promise<unknown>) {
	if (busy.value) return;
	busy.value = button;
	problem.value = "";
	stopped.value = [];
	try {
		await change();
	} catch (error) {
		problem.value = getErrorText(error);
	}
	busy.value = "";
}

const tap = (people: Arrival[], button: string) => work(button, () => send(people));

const confirm = (person: Arrival) =>
	work(person.registration, async () => {
		await post("campit.arrive.confirm_place", { registration: person.registration });
		toast.success(__("Confirmed: {0}", [person.name]));
		emit("changed", false);
	});

function askWhy() {
	for (const person of overridable.value) ticks[person.registration] = true;
	isAsking.value = true;
}

const checkInAnyway = (reason: string) =>
	send(
		overridable.value.filter((person) => ticks[person.registration]),
		reason
	);
</script>
