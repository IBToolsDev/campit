<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What needs somebody now, the most urgent first. Each line leads to where it ends. -->
	<section
		class="mt-5 rounded-5 border-2 border-outline-red-4 px-4 py-2"
		:aria-labelledby="titleId"
	>
		<h2 :id="titleId" class="sr-only">{{ __("Needs you now") }}</h2>
		<ul class="divide-y divide-outline-gray-2">
			<li v-for="line in lines" :key="line.key">
				<component
					:is="line.href ? 'a' : line.to ? RouterLink : 'button'"
					v-bind="
						line.href
							? { href: line.href }
							: line.to
							? { to: line.to }
							: { type: 'button' }
					"
					class="flex min-h-14 w-full items-center gap-3 py-3 text-start"
					@click="line.to || line.href || emit('open')"
				>
					<span class="size-5 shrink-0 self-start text-ink-red-8" :class="line.icon" />
					<span class="min-w-0 flex-1">
						<span class="block text-lg-semibold text-ink-red-8">{{ line.title }}</span>
						<span v-if="line.names" class="block text-lg-medium text-ink-gray-9">
							{{ line.names }}
						</span>
						<span class="block text-base text-ink-gray-7">{{ line.about }}</span>
					</span>
					<span
						class="lucide-chevron-right size-5 shrink-0 text-ink-gray-7 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</component>
			</li>
		</ul>
	</section>
</template>

<script setup lang="ts">
import { computed, useId } from "vue";
import { RouterLink } from "vue-router";

import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import { getIncidentAddress, joinSome, type Incident, type Red } from "./today";

const props = defineProps<{ red: Red[] }>();
/** Show the staff whose checks are not complete. */
const emit = defineEmits<{ open: [] }>();
const titleId = useId();

const LINES = {
	still_here: {
		icon: "lucide-clock-alert",
		getTitle: (count: number) => __("Still here: {0}", [count]),
		about: __("Their day or their camp week is over."),
		to: "/staff/depart",
	},
	not_released: {
		icon: "lucide-clock-alert",
		getTitle: (count: number) => __("Not released on an earlier day: {0}", [count]),
		about: __("The camp does not know who came for them."),
		to: "/staff/depart",
	},
	checks: {
		icon: "lucide-shield-alert",
		getTitle: (count: number) => __("Staff checks not complete: {0}", [count]),
		about: __("They are on duty in this camp week."),
	},
};

interface Line {
	key: string;
	icon: string;
	title: string;
	names: string;
	about: string;
	/** A page of the office, or of the staff app. Without both it opens the list here. */
	href?: string;
	to?: string;
}

function describeIncident(incident: Incident): Line {
	return {
		key: incident.incident,
		icon: "lucide-siren",
		title: __("Urgent: {0}", [incident.incident_type]),
		names: incident.people
			.map(({ name, cabin }) => (cabin ? `${name} (${cabin})` : name))
			.join(", "),
		about: `${__("Reported by {0}", [incident.reporter])} · ${formatMoment(incident.at)}`,
		href: getIncidentAddress(incident),
	};
}

const lines = computed(() =>
	props.red.flatMap((red): Line[] => {
		if (red.kind === "incident") return red.rows.map(describeIncident);
		if (red.kind === "staff_still_here") return [];
		const { getTitle, ...line } = LINES[red.kind];
		const [title, names] = [getTitle(red.rows.length), joinSome(red.rows)];
		return [{ ...line, key: red.kind, title, names }];
	})
);
</script>
