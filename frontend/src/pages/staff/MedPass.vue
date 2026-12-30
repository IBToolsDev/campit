<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The round of the nurse: first what is late, then the campers of one pass by cabin. One tap for each dose. -->
	<PageBody :title="__('Med Pass')" class="!pb-0">
		<LoadState :resource="pass">
			<DayPicker
				class="mt-3"
				:model-value="pass.data!.day"
				:first="addDays(getToday(), -DAYS_BACK)"
				:last="addDays(getToday(), 1)"
				@update:model-value="open"
			/>
			<RouterLink
				v-if="pass.data!.not_accepted"
				to="/staff/arrivals"
				class="mt-3 flex min-h-11 items-center gap-2 text-p-base text-ink-amber-8 underline"
			>
				<span class="lucide-circle-alert size-5 shrink-0" aria-hidden="true" />
				{{
					__("Campers with a medicine that you have not accepted: {0}", [
						pass.data!.not_accepted,
					])
				}}
			</RouterLink>
			<div v-if="passes.length" class="mt-2 flex flex-wrap gap-2">
				<button
					v-for="one in passes"
					:key="one.pass_time"
					type="button"
					class="min-h-12 flex-1 whitespace-nowrap rounded-5 border px-3 py-1.5 text-center"
					:class="
						one.pass_time === pass.data!.pass_time
							? 'border-accent shadow-[inset_0_0_0_1px_var(--accent)]'
							: 'border-outline-gray-3'
					"
					:aria-pressed="one.pass_time === pass.data!.pass_time"
					@click="open(pass.data!.day, one.pass_time)"
				>
					<span class="block text-base-medium text-ink-gray-9">{{
						getPassName(one)
					}}</span>
					<span
						class="block text-sm"
						:class="one.to_give ? 'text-ink-gray-8' : 'text-ink-green-8'"
					>
						{{ one.to_give ? __("{0} to give", [one.to_give]) : __("Done") }}
					</span>
				</button>
			</div>

			<p v-if="chosen && !chosen.is_open" class="mt-3 text-p-base text-ink-amber-8">
				{{ __("This pass begins at {0}.", [formatMoment(chosen.due_on)]) }}
			</p>

			<section v-if="late.length" class="mt-6" :aria-labelledby="lateId">
				<h2 :id="lateId" class="flex items-center gap-2 text-xl-semibold text-ink-red-8">
					<span class="lucide-circle-alert size-5" aria-hidden="true" />{{ __("Late") }}
				</h2>
				<p class="text-p-base text-ink-gray-7">
					{{ __("Nobody has said what happened with these.") }}
				</p>
				<PassCard
					v-for="group in late"
					:key="group.person"
					class="border-outline-red-3"
					is-late
					:camper="pass.data!.people[group.person]"
					:doses="group.doses"
					:get-answer="getAnswer"
					@answered="keep"
					@changed="pass.reload()"
				/>
			</section>

			<TextInput
				v-if="isLong"
				v-model="search"
				type="search"
				class="mt-6"
				autocomplete="off"
				:label="__('Find a camper')"
			/>
			<section
				v-for="{ cabin, groups } in cabins"
				:key="cabin ?? ''"
				class="mt-6"
				:aria-label="cabin ?? __('No cabin')"
			>
				<h2
					class="flex items-baseline justify-between gap-3 text-xl-semibold text-ink-gray-9"
				>
					{{ cabin ?? __("No cabin") }}
					<span class="shrink-0 text-base text-ink-gray-7">{{
						getProgress(groups)
					}}</span>
				</h2>
				<PassCard
					v-for="group in groups"
					:key="group.person"
					class="border-outline-gray-3"
					:camper="pass.data!.people[group.person]"
					:doses="group.doses"
					:get-answer="getAnswer"
					@answered="keep"
					@changed="pass.reload()"
				/>
			</section>
			<section v-if="beforeArrival.length" class="mt-6" :aria-label="__('Before they came')">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Before they came") }}</h2>
				<p class="text-p-base text-ink-gray-7">
					{{
						__(
							"These campers came after this pass, so Campit takes it that they had the dose at home. Did you give it at camp? Then write it down."
						)
					}}
				</p>
				<PassCard
					v-for="group in beforeArrival"
					:key="group.person"
					class="border-outline-gray-3"
					:camper="pass.data!.people[group.person]"
					:doses="group.doses"
					:get-answer="getAnswer"
					@answered="keep"
					@changed="pass.reload()"
				/>
			</section>
			<p
				v-if="search && !cabins.length && !beforeArrival.length"
				class="mt-6 text-p-lg text-ink-gray-7"
			>
				{{ __("Nobody of this name has a medicine at this pass.") }}
			</p>
			<EmptyState
				v-if="!passes.length && !late.length"
				drawing="first-aid"
				:title="__('No medicines on this day')"
				:body="
					__('The medicines that you accept on Arrivals show here when they are due.')
				"
			/>
			<div class="h-6 shrink-0" />
			<BottomAction>
				<Button
					size="lg"
					class="min-h-12 w-full"
					route="/staff/as-needed"
					:label="__('Give Something as Needed')"
				/>
			</BottomAction>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { Button, TextInput } from "frappe-ui";
import { computed, reactive, ref, useId } from "vue";

import { useRead } from "@/api";
import BottomAction from "@/components/BottomAction.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { addDays, formatMoment, getToday } from "@/dates";
import { __ } from "@/translate";

import DayPicker from "./DayPicker.vue";
import { fits } from "./names";
import {
	getPassName,
	isWaiting,
	type Answer,
	type Camper,
	type Dose,
	type Group,
} from "./nurse/nurse";
import PassCard from "./nurse/PassCard.vue";
import { useFresh } from "./useFresh";

/** What campit.cmp_health.med_pass.get_pass() answers. */
interface Pass {
	day: string;
	pass_time: string | null;
	passes: {
		pass_time: string;
		label: string;
		due_on: string;
		to_give: number;
		is_open: boolean;
	}[];
	late: Dose[];
	cabins: { cabin: string | null; doses: Dose[] }[];
	/** The doses of this pass for campers who came after it. Nobody waits for them. */
	before_arrival: Dose[];
	people: Record<string, Camper>;
	/** How many campers who are here have a medicine that waits on Arrivals and shows in no pass. */
	not_accepted: number;
}

/** So far back the camp still takes a dose. */
const DAYS_BACK = 7;
/** With more campers than this at one pass, a name is faster to type than to look for. */
const MANY = 8;

const lateId = useId();
/** The day and the pass that the nurse chose. Without them the camp gives those of this hour. */
const wish: { day?: string; pass_time?: string } = {};
const pass = useRead<Pass>("campit.cmp_health.med_pass.get_pass", () => ({ ...wish }));
useFresh(() => pass.reload());

function open(day: string, pass_time?: string) {
	Object.assign(wish, { day, pass_time });
	search.value = "";
	pass.reload();
}

/** What the camp answered to each tap. A list that was asked before the tap can come after it, so the newer of the
 * two counts. */
const answers = reactive(new Map<string, Answer>());
const getKey = (dose: Dose) => [dose.medication, dose.day, dose.pass_time].join("|");
function getAnswer(dose: Dose): Answer | undefined {
	const answer = answers.get(getKey(dose));
	const isOld =
		dose.recorded && answer && dose.recorded.recorded_on >= answer.recorded.recorded_on;
	return isOld ? undefined : answer;
}
const keep = (dose: Dose, answer: Answer) => answers.set(getKey(dose), answer);
const isOpen = (dose: Dose) => isWaiting(getAnswer(dose)?.recorded ?? dose.recorded);

const search = ref("");
const late = computed(() => toGroups(pass.data!.late));
const beforeArrival = computed(() => toGroups(pass.data!.before_arrival.filter(isWanted)));
const cabins = computed(() =>
	pass
		.data!.cabins.map(({ cabin, doses }) => ({
			cabin,
			groups: toGroups(doses.filter(isWanted)),
		}))
		.filter(({ groups }) => groups.length)
);
const isLong = computed(
	() =>
		new Set(pass.data!.cabins.flatMap(({ doses }) => doses.map((dose) => dose.person))).size >
		MANY
);
const isWanted = ({ person }: Dose) => fits(pass.data!.people[person].name, search.value);

/** The passes of the day, with what is still to give after the last tap. */
const passes = computed(() => {
	const { day, passes, late, cabins } = pass.data!;
	const done = [...late, ...cabins.flatMap(({ doses }) => doses)].filter(
		(dose) => dose.day === day && isWaiting(dose.recorded) && !isOpen(dose)
	);
	return passes.map((one) => ({
		...one,
		to_give: one.to_give - done.filter((dose) => dose.pass_time === one.pass_time).length,
	}));
});
const chosen = computed(() => passes.value.find((one) => one.pass_time === pass.data!.pass_time));

function toGroups(doses: Dose[]): Group[] {
	const groups = new Map<string, Group>();
	for (const dose of doses) {
		const group = groups.get(dose.person) ?? { person: dose.person, doses: [] };
		group.doses.push(dose);
		groups.set(dose.person, group);
	}
	return [...groups.values()];
}

function getProgress(groups: Group[]): string {
	const open = groups.flatMap(({ doses }) => doses).filter(isOpen).length;
	return open ? __("{0} to give", [open]) : __("Done");
}
</script>
