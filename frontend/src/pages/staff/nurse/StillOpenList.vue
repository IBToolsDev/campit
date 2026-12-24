<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<LoadState :resource="read">
		<ul class="mt-3 divide-y divide-outline-gray-2">
			<li
				v-for="one in read.data!.medicines"
				:key="one.medication"
				class="flex items-start gap-2 py-3"
			>
				<div class="min-w-0 flex-1 break-words text-p-base text-ink-gray-7">
					<p class="text-lg-medium text-ink-gray-9">{{ one.name }}</p>
					<p class="text-ink-gray-9">{{ one.medication_name }}</p>
					<p>{{ one.week }}</p>
				</div>
				<MedicineMenu
					is-stopped
					:medication="one.medication"
					:name="one.medication_name"
					:count-left="one.count_left"
					:count-per-dose="one.count_per_dose"
					@changed="again"
				/>
			</li>
			<li v-for="one in read.data!.visits" :key="one.visit" class="py-3">
				<div class="break-words text-p-base text-ink-gray-7">
					<p class="text-lg-medium text-ink-gray-9">{{ one.name }}</p>
					<p class="line-clamp-2 text-ink-gray-9">{{ one.complaint }}</p>
					<p>{{ [one.week, formatMoment(one.visit_on)].filter(Boolean).join(" · ") }}</p>
				</div>
				<Button
					size="lg"
					class="mt-2 min-h-11"
					:loading="isSaving"
					:label="__('Close the Visit')"
					@click="close(one)"
				/>
			</li>
		</ul>
		<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
		<AskSheet :asked="asked" />
	</LoadState>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref } from "vue";

import { getErrorText, post, useRead } from "@/api";
import LoadState from "@/components/LoadState.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import AskSheet from "./AskSheet.vue";
import MedicineMenu from "./MedicineMenu.vue";
import { useAsk } from "./useAsk";
import { leavesCamp, OUTCOMES } from "./visit";

interface OpenVisit {
	visit: string;
	name: string;
	week: string | null;
	visit_on: string;
	complaint: string;
	modified: string;
}

const emit = defineEmits<{ changed: [] }>();

/** What campit.cmp_health.after_camp.get_still_open() answers. */
const read = useRead<{
	medicines: {
		medication: string;
		medication_name: string;
		name: string;
		week: string;
		count_left: number | null;
		count_per_dose: number | null;
	}[];
	visits: OpenVisit[];
}>("campit.cmp_health.after_camp.get_still_open");

const { asked, ask } = useAsk();
const isSaving = ref(false);
const problem = ref("");

async function again() {
	await read.reload();
	emit("changed");
}

async function close({ visit, name, modified }: OpenVisit) {
	const outcome = await ask({
		kind: "choice",
		title: name,
		label: __("How did it end?"),
		choices: OUTCOMES,
	});
	if (!outcome) return;
	const parent_contact_notes = leavesCamp(outcome)
		? await ask({
				kind: "text",
				title: name,
				label: __("What did they say, or did nobody answer?"),
		  })
		: "";
	if (parent_contact_notes === undefined) return;

	const values = { outcome, ...(parent_contact_notes && { parent_contact_notes }) };
	isSaving.value = true;
	problem.value = "";
	try {
		await post("campit.cmp_health.visits.save_visit", {
			visit,
			person: null,
			values,
			send_key: null,
			modified,
		});
		await again();
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
}
</script>
