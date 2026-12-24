<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="__('Choose the camp weeks')"
		:step="step"
		:steps="steps"
		:back="back"
		:action="__('Continue')"
		:problem="hasProblem ? __('Please check the camp weeks above.') : ''"
		@next="goOn"
	>
		<div v-if="cart.again && (register.group || groups.length)" class="space-y-2">
			<template v-if="!register.group">
				<p v-for="[name, group] in groups" :key="name" class="text-p-lg text-ink-gray-7">
					{{
						__(
							"Last year {0} came with {1}. Ask your leader for the new code, or register without the group.",
							[name, group]
						)
					}}
				</p>
			</template>
			<GroupCode :register="register" :reload="reload" />
		</div>
		<fieldset
			v-for="one in people"
			:key="one.name"
			:aria-describedby="problems[one.name] ? `problem-${one.name}` : undefined"
		>
			<legend class="mb-3 flex w-full items-center gap-3">
				<Avatar
					size="xl"
					class="shrink-0"
					:label="one.full_name"
					:image="one.photo || undefined"
					aria-hidden="true"
				/>
				<span class="text-xl-semibold text-ink-gray-9">{{ one.first_name }}</span>
				<span class="text-base text-ink-gray-6">{{ getAbout(one) }}</span>
			</legend>
			<p
				v-if="problems[one.name]"
				:id="`problem-${one.name}`"
				tabindex="-1"
				class="problem mb-3 text-base text-ink-red-7"
			>
				{{ problems[one.name] }}
			</p>
			<p v-if="getMiss(one.name)" class="mb-3 text-base text-ink-gray-7">
				{{ getMiss(one.name) }}
			</p>

			<div class="grid grid-cols-2 gap-3">
				<template v-for="session in getSessions(one.name)" :key="session.name">
					<PickRow
						:label="session.title"
						:class="{ 'col-span-2': !isWeekOfDays(session) }"
						:disabled="!canJoin(getChoice(one.name, session.name))"
						:model-value="
							getState(one.name, session) === 'Registered' ||
							!!getLine(one.name, session.name)
						"
						@update:model-value="pick(one.name, session.name, $event)"
					>
						<span class="block">
							{{
								(isWeekOfDays(session) ? formatShortDays : formatDays)(
									session.start_date,
									session.end_date
								)
							}}
						</span>
						<span
							v-if="isPaid && getState(one.name, session) !== 'Registered'"
							class="block text-base-medium text-ink-gray-8"
						>
							{{ getPrice(one.name, session) }}
						</span>
						<StatusText
							v-if="getWords(one.name, session)"
							class="mt-1"
							v-bind="getWords(one.name, session)!"
						/>
						<span v-if="getChoice(one.name, session.name).is_clash" class="mt-1 block">
							{{ getChoice(one.name, session.name).reason }}
						</span>
					</PickRow>
					<Select
						v-if="getOpenLine(one.name, session)"
						v-model="getOpenLine(one.name, session)!.selection"
						size="lg"
						variant="outline"
						class="col-span-2 w-full pb-2"
						:label="__('{0} comes to {1} as', [one.first_name, session.title])"
						:options="getOptions(one.name, session)"
						:placeholder="__('Choose one')"
						:error="
							isChecked && !getOpenLine(one.name, session)!.selection
								? __('Choose one.')
								: undefined
						"
					/>
				</template>
			</div>
			<button
				v-if="cart.again && people.length > 1"
				type="button"
				class="mt-1 min-h-11 text-start text-base-medium text-ink-gray-7 underline underline-offset-4"
				@click="setPerson(register, one.name, false)"
			>
				{{ __("{0} is not coming", [one.first_name]) }}
			</button>
		</fieldset>
		<RouterLink
			v-if="cart.again"
			to="/register"
			class="inline-flex min-h-11 items-center text-lg-medium text-ink-gray-9 underline underline-offset-4"
		>
			{{ __("Is someone else coming too?") }}
		</RouterLink>
	</StepPage>
</template>

<script setup lang="ts">
import { Avatar, Select } from "frappe-ui";
import { computed, nextTick, ref } from "vue";
import { useRouter } from "vue-router";

import PickRow from "@/components/PickRow.vue";
import StatusText, { STATUSES } from "@/components/StatusText.vue";
import StepPage from "@/components/StepPage.vue";
import { formatDays, formatShortDays } from "@/dates";
import { formatMoney, formatPrices, isPaid } from "@/money";
import { __ } from "@/translate";

import {
	cart,
	getAgain,
	getLine,
	getLines,
	isAboutQuestions,
	refusals,
	setPerson,
	setSession,
} from "./cart";
import GroupCode from "./GroupCode.vue";
import { canJoin, getAbout, isPaidByGroup, type Session, type State, type Step } from "./types";

const props = defineProps<Step>();
const router = useRouter();

/** What a family should know before it picks a camp week. */
const WORDS: Partial<Record<State, { label: string; icon: string; ink: string }>> = {
	"Few left": { label: __("Few left"), icon: "lucide-hourglass", ink: "text-ink-amber-8" },
	Waitlist: { label: __("Join Waitlist"), icon: "lucide-list-ordered", ink: "text-ink-amber-8" },
};

const people = computed(() =>
	[...props.register.children, ...props.register.people].filter((one) =>
		cart.people.includes(one.name)
	)
);
/** Who came with a group last season: [first name, group]. */
const groups = computed(() =>
	people.value.flatMap((one) => {
		const group = getAgain(props.register, one.name)?.came_with;
		return group ? [[one.first_name, group]] : [];
	})
);
const getChoice = (person: string, session: string) => props.register.choices[person]?.[session];
const getState = (person: string, session: Session) => getChoice(person, session.name).state;
const getWords = (person: string, session: Session) => {
	const { state, status } = getChoice(person, session.name);
	return status ? STATUSES[status] : WORDS[state];
};
const getSessions = (person: string) =>
	props.register.sessions.filter((session) => {
		const choice = getChoice(person, session.name);
		return canJoin(choice) || choice?.state === "Registered" || !!choice?.is_clash;
	});

/** The weeks of a day camp stand two in a row: a family picks several of them. */
const isWeekOfDays = (session: Session) => session.session_type === "Day Camp Week";

/** Why this person cannot come to the camp week that the family came for. */
function getMiss(person: string): string | null {
	const choice = getChoice(person, cart.wanted || "");
	return choice?.state === "Not eligible" ? choice.reason : null;
}

/** The line of a picked session to which this person can come as one of several, such as Adult or Child. */
const getOpenLine = (person: string, session: Session) =>
	getChoice(person, session.name).selections.length > 1
		? getLine(person, session.name)
		: undefined;

const getPrices = (session: Session, selections: string[]) =>
	session.selections
		.filter(({ selection }) => selections.includes(selection))
		.map(({ price }) => price || 0);

/** What the session costs this person: the price of the selection, or of those to choose from. */
function getPrice(person: string, session: Session): string {
	if (isPaidByGroup(props.register, session.name))
		return __("{0} pays for this.", [props.register.group!.organization]);
	const picked = getLine(person, session.name)?.selection;
	const { selections } = getChoice(person, session.name);
	return formatPrices(getPrices(session, picked ? [picked] : selections));
}

const getOptions = (person: string, session: Session) =>
	getChoice(person, session.name).selections.map((selection) => {
		const [price] = getPrices(session, [selection]);
		const label = price ? `${selection}, ${formatMoney(price)}` : selection;
		return { label, value: selection };
	});

const isChecked = ref(false);
const checked = ref<Record<string, string>>({});
/** By person: what the server refused, or what is still to do. */
const problems = computed(() => ({
	...checked.value,
	...Object.fromEntries(
		refusals.value
			.filter((refusal) => !isAboutQuestions(refusal))
			.map((refusal) => [refusal.attendee, refusal.message])
	),
}));
const hasProblem = computed(
	() =>
		Object.values(problems.value).some(Boolean) ||
		(isChecked.value &&
			cart.lines.some(
				({ attendee, session, selection }) =>
					!selection && getChoice(attendee, session)?.selections.length > 1
			))
);

function pick(person: string, session: string, isGoing: boolean) {
	checked.value = { ...checked.value, [person]: "" };
	setSession(props.register, person, session, isGoing);
}

function check(person: string, name: string): string {
	const lines = getLines(props.register).filter((line) => line.attendee === person);
	if (!lines.length) return __("Choose a camp week for {0}.", [name]);
	// In the order of their first days, so only neighbors can meet.
	const next = lines.findIndex(
		({ place }, index) => index && place.starts < lines[index - 1].place.ends
	);
	if (next > 0)
		return __("{0} and {1} are on the same days. Choose one for {2}.", [
			lines[next - 1].place.title,
			lines[next].place.title,
			name,
		]);
	return "";
}

async function goOn() {
	isChecked.value = true;
	refusals.value = refusals.value.filter(isAboutQuestions);
	checked.value = Object.fromEntries(
		people.value.map((one) => [one.name, check(one.name, one.first_name)])
	);
	if (!hasProblem.value) return router.push(props.next);
	await nextTick();
	document.querySelector<HTMLElement>("main .problem, main [aria-invalid=true]")?.focus();
}
</script>
