<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who of a household, a group or the staff is here, and with whom they leave. One tap on the adult, and one on
	     Release. -->
	<CardFrame :title="card.title" :about="about" :is-closed="isClosed">
		<RedStop v-if="guarded.length" :people="guarded" />
		<ul class="divide-y divide-outline-gray-2">
			<PersonRow v-for="person in card.people" :key="person.registration" :person="person">
				<NoteLine v-if="person.left" icon="lucide-log-out">{{ getEnd(person) }}</NoteLine>
				<NoteLine v-else-if="person.is_left_open" icon="lucide-octagon-alert" tone="red">
					{{
						person.is_over
							? __(
									"Nobody released them on {0}, and the camp week is over. A Camp Manager taps They Went Home.",
									[formatDay(person.since!.split(" ")[0])]
							  )
							: __("Nobody released them on {0}. Check them in for today first.", [
									formatDay(person.since!.split(" ")[0]),
							  ])
					}}
				</NoteLine>
				<NoteLine v-else-if="!person.check_in" icon="lucide-circle-dashed">
					{{ __("Not here") }}
				</NoteLine>
				<NoteLine v-else-if="person.is_late" icon="lucide-clock-alert" tone="red">
					{{ __("Still here, since {0}", [formatMoment(person.since!)]) }}
				</NoteLine>
				<NoteLine v-if="isKept(person)" icon="lucide-octagon-x" tone="red">
					{{ __("Does not leave with the group.") }}
					<button
						type="button"
						class="min-h-11 text-start font-semibold underline underline-offset-4"
						@click="emit('open', person.name)"
					>
						{{ __("Open the card of {0}", [person.first_name]) }}
					</button>
				</NoteLine>
				<NoteLine v-if="stays.includes(person)" icon="lucide-circle-x" tone="red">
					{{
						__("Stays here. {0} is not on the list of {1}.", [
							chosen!.name,
							person.first_name,
						])
					}}
				</NoteLine>
				<NoteLine v-for="words in person.nurse" :key="words" icon="lucide-stethoscope">
					{{ words }}
				</NoteLine>
				<NoteLine
					v-if="person.travels_with && card.kind !== 'group' && isHere(person)"
					icon="lucide-bus"
				>
					{{ __("Travels home with {0}", [person.travels_with]) }}
				</NoteLine>
				<template #side>
					<UndoButton
						v-if="person.left && person.can_undo"
						:title="__('Undo the release of {0}', [person.name])"
						:check-in="person.check_in!"
						status="Released"
						@undone="emit('changed', false)"
					/>
					<Button
						v-else-if="isHere(person) && person.goes_alone"
						size="lg"
						variant="outline"
						class="min-h-11 shrink-0"
						:loading="busy === person.registration"
						:aria-label="__('Check out {0}', [person.name])"
						@click="tap([person], {}, person.registration)"
					>
						{{ __("Check Out") }}
					</Button>
					<label
						v-else-if="isHere(person) && children.length > 1 && !isKept(person)"
						class="-m-2 flex size-12 shrink-0 cursor-pointer items-center justify-center"
					>
						<span class="sr-only">{{ __("{0} leaves now", [person.name]) }}</span>
						<input
							v-model="picked"
							type="checkbox"
							class="size-6 rounded-2 border-outline-gray-5 bg-surface-base text-accent focus:ring-0 focus:ring-offset-0"
							:value="person.registration"
						/>
					</label>
				</template>
			</PersonRow>
		</ul>

		<AdultChoice
			v-if="card.kind === 'household' && children.length"
			v-model="adult"
			:adults="card.adults"
			:children="children"
		/>
		<p v-else-if="card.leader && children.length" class="mt-2 text-p-lg text-ink-gray-8">
			{{ __("With {0}, who leads the group", [card.leader]) }}
		</p>

		<StoppedList :stopped="stopped" />
		<p v-if="problem" role="alert" class="mt-3 text-base text-ink-red-7">{{ problem }}</p>
		<div v-if="children.length || alone.length > 1" class="gate-actions">
			<Button
				v-if="children.length"
				size="lg"
				variant="solid"
				class="min-h-12 w-full"
				:class="{ 'main-action': leaving.length }"
				:disabled="!leaving.length"
				:loading="busy === RELEASE"
				:label="releaseLabel"
				@click="tap(leaving, taker, RELEASE)"
			/>
			<Button
				v-if="alone.length > 1"
				size="lg"
				variant="solid"
				class="main-action min-h-12 w-full"
				:loading="busy === ALL"
				:label="__('Check Out All ({0})', [alone.length])"
				@click="tap(alone, {}, ALL)"
			/>
			<template v-if="children.length">
				<Button
					v-if="isManager"
					size="lg"
					variant="outline"
					class="min-h-12 w-full"
					:disabled="!ticked.length"
					:label="card.leader ? __('Another Driver') : __('Somebody Else')"
					@click="isAsking = true"
				/>
				<p v-else class="text-base text-ink-gray-7">
					{{ __("Is it somebody else? Keep the child, and call the director.") }}
				</p>
			</template>
		</div>
		<ReleaseSheet v-model:open="isAsking" :names="tickedNames" :send="releaseToOther" />
	</CardFrame>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText, post } from "@/api";
import { formatDay, formatMoment } from "@/dates";
import { __ } from "@/translate";

import AdultChoice from "./AdultChoice.vue";
import CardFrame from "./CardFrame.vue";
import { isManager, joinNames } from "./gate";
import NoteLine from "./NoteLine.vue";
import PersonRow from "./PersonRow.vue";
import RedStop from "./RedStop.vue";
import ReleaseSheet from "./ReleaseSheet.vue";
import StoppedList from "./StoppedList.vue";
import type { Departure, DepartureCard, Stopped } from "./types";
import UndoButton from "./UndoButton.vue";

const props = withDefaults(defineProps<{ card: DepartureCard; isClosed?: boolean }>(), {
	isClosed: undefined,
});
const emit = defineEmits<{
	/** With true when nobody of this card is left to do. */
	changed: [isDone: boolean];
	/** Search for someone who has to leave by their own card. */
	open: [name: string];
}>();

/** Who takes someone home, as campit.depart.release() reads it. Someone who goes alone has nobody. */
type Taker = { key?: string; group_reservation?: string; name?: string };
interface Released {
	released: { check_in: string; name: string }[];
	stopped: (Stopped & { check_in: string })[];
}

const RELEASE = "release";
const ALL = "all";
/** More names than these make a button too long. */
const MOST_NAMES = 3;

const isHere = (person: Departure) => !!person.check_in && !person.left && !person.is_left_open;
/** With the group goes nobody whom somebody must not take. */
const isKept = (person: Departure) =>
	props.card.kind === "group" && isHere(person) && !!person.stops.length;

const here = computed(() => props.card.people.filter(isHere));
const alone = computed(() => here.value.filter((person) => person.goes_alone));
/** Those who leave with an adult. */
const children = computed(() => here.value.filter((person) => !person.goes_alone));
const guarded = computed(() =>
	props.card.kind === "group" ? [] : here.value.filter((person) => person.stops.length)
);

const about = computed(() =>
	props.card.kind === "household" ? null : __("{0} here", [here.value.length])
);

/** The registrations with a tick, at first all of the family. */
const picked = ref(props.card.people.map((person) => person.registration));
const ticked = computed(() =>
	children.value.filter((child) => picked.value.includes(child.registration) && !isKept(child))
);
const tickedNames = computed(() => getNames(ticked.value));

/** The key of the adult on the card who stands there. */
const adult = ref("");
const chosen = computed(() => props.card.adults.find((one) => one.key === adult.value));
const taker = computed<Taker>(() =>
	props.card.kind === "group"
		? { group_reservation: props.card.key.replace(/^group:/, "") }
		: { key: adult.value }
);
const leaving = computed(() => {
	if (props.card.kind === "group") return ticked.value;
	return ticked.value.filter((child) => chosen.value && child.adults.includes(adult.value));
});
const stays = computed(() =>
	chosen.value ? ticked.value.filter((child) => !child.adults.includes(adult.value)) : []
);
const releaseLabel = computed(() => {
	if (props.card.kind === "group") return __("Release Group ({0})", [leaving.value.length]);
	if (!chosen.value) return __("Release");
	if (!leaving.value.length) return __("Nobody leaves with this adult");
	return __("Release {0}", [getNames(leaving.value)]);
});

const getNames = (people: Departure[]): string =>
	people.length > MOST_NAMES
		? __("{0} campers", [people.length])
		: joinNames(people.map((person) => person.first_name));

function getEnd({ left }: Departure): string {
	const { at, by } = left!;
	return left!.with
		? __("Left at {0} with {1}. Released by {2}.", [formatMoment(at), left!.with, by])
		: __("Left at {0}. Released by {1}.", [formatMoment(at), by]);
}

/** Which button waits for the server. */
const busy = ref("");
const problem = ref("");
const stopped = ref<Stopped[]>([]);
const isAsking = ref(false);

async function release(
	people: Departure[],
	taker: Taker,
	more: { override_reason?: string; confirmed?: boolean } = {}
): Promise<Stopped[]> {
	const answer = await post<Released>("campit.depart.release", {
		check_ins: people.map((person) => person.check_in),
		adult: taker,
		...more,
	});
	const left = answer.released.map((one) => one.check_in);
	if (left.length)
		toast.success(__("Released: {0}", [joinNames(answer.released.map((one) => one.name))]));
	stopped.value = answer.stopped.filter((one) => !one.asks_again);
	if (left.length || stopped.value.length) {
		adult.value = "";
		emit(
			"changed",
			here.value.every((person) => left.includes(person.check_in!))
		);
	}
	return answer.stopped;
}

/** One tap at a time. A tap that failed says so, and nobody has left. */
async function tap(people: Departure[], taker: Taker, button: string) {
	if (busy.value) return;
	busy.value = button;
	problem.value = "";
	stopped.value = [];
	try {
		await release(people, taker);
	} catch (error) {
		problem.value = getErrorText(error);
	}
	busy.value = "";
}

/** The release by a Camp Manager. It returns what they must answer first, for each child with a red note. */
async function releaseToOther(name: string, reason: string, confirmed: boolean): Promise<string> {
	problem.value = "";
	stopped.value = [];
	const group = props.card.kind === "group" ? taker.value : {};
	const kept = await release(
		ticked.value,
		{ ...group, name },
		{ override_reason: reason, confirmed }
	);
	const questions = kept.filter((one) => one.asks_again).map((one) => one.why);
	return questions.join(" ");
}
</script>
