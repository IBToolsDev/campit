<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The lines of one day, the one of this hour with a mark. -->
	<LoadState :resource="schedule">
		<ol v-if="schedule.data!.length" class="mt-4 divide-y divide-outline-gray-1">
			<li
				v-for="line in schedule.data"
				:key="line.name"
				class="flex gap-4 py-3"
				:aria-current="isNow(line) ? 'time' : undefined"
			>
				<h3 v-if="line.is_header" class="pt-3 text-xl-semibold text-ink-gray-9">
					{{ line.description }}
				</h3>
				<template v-else>
					<p class="w-20 shrink-0 text-base text-ink-gray-7">
						<span class="block text-lg-medium text-ink-gray-9">
							{{ getTime(line.start) }}
						</span>
						<span v-if="line.end">{{ __("to {0}", [getTime(line.end)]) }}</span>
					</p>
					<div class="min-w-0 flex-1 text-p-lg text-ink-gray-7">
						<p class="whitespace-pre-line break-words text-lg-medium text-ink-gray-9">
							{{ line.description }}
						</p>
						<p v-if="isNow(line)" class="text-base-semibold text-accent">
							{{ __("Now") }}
						</p>
						<p v-if="line.place">{{ line.place }}</p>
						<p v-if="line.audience !== 'Everyone'">
							{{ __("For: {0}", [line.cabin || AUDIENCES[line.audience]]) }}
						</p>
						<p v-if="line.notes" class="whitespace-pre-line break-words">
							{{ line.notes }}
						</p>
					</div>
				</template>
			</li>
		</ol>
		<EmptyState
			v-else
			drawing="sunrise"
			:title="__('Nothing on this day yet')"
			:body="__('What the office writes into the schedule shows here.')"
		/>
	</LoadState>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";

import { useRead } from "@/api";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import { formatTime, getToday } from "@/dates";
import { __ } from "@/translate";

import { staff } from "./staff";

/** A line of the schedule. The times are such as "2027-07-05 08:00:00", by the clock of the camp. */
interface Line {
	name: string;
	start: string;
	end: string | null;
	description: string;
	place: string | null;
	notes: string | null;
	audience: "Everyone" | "Staff" | "Girls" | "Boys" | "Cabin";
	is_header: 0 | 1;
	cabin: string | null;
}

const props = defineProps<{ session: string; day: string }>();

const AUDIENCES: Record<Line["audience"], string> = {
	Everyone: __("Everyone"),
	Staff: __("Staff"),
	Girls: __("Girls"),
	Boys: __("Boys"),
	Cabin: __("Cabin"),
};

const schedule = useRead<Line[]>("campit.cmp_camp.cabins.get_schedule", {
	session: props.session,
	day: props.day,
});
// The office changes a schedule during the camp week. The staff app asks again each few minutes, and this with it.
watch(
	() => staff.data,
	() => schedule.reload()
);

/** The time here, written as in a line. */
const getNow = () => `${getToday()} ${new Date().toTimeString().slice(0, 8)}`;
const now = ref(getNow());
const timer = window.setInterval(() => (now.value = getNow()), 60_000);
onBeforeUnmount(() => window.clearInterval(timer));

const isNow = ({ start, end }: Line) => Boolean(end) && start <= now.value && now.value < end!;
const getTime = (moment: string) => formatTime(moment.split(" ")[1]);
</script>
