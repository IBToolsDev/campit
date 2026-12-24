<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The list behind a number, and the way to where somebody can do something about it. -->
	<AppSheet v-model:open="isOpen" :title="title">
		<div class="space-y-5">
			<p v-if="note" class="text-p-lg text-ink-gray-7">{{ note }}</p>
			<section v-for="part in parts" :key="part.title">
				<h3 v-if="parts.length > 1" class="text-lg-semibold text-ink-gray-9">
					{{ part.title }}
				</h3>
				<ul class="divide-y divide-outline-gray-2">
					<li v-for="(line, index) in part.lines" :key="index">
						<component
							:is="line.href ? 'a' : 'div'"
							:href="line.href"
							class="flex min-h-11 items-center gap-3 py-2 text-base text-ink-gray-7"
						>
							<span class="min-w-0 flex-1">
								<span class="block break-words text-lg-medium text-ink-gray-9">
									{{ line.title }}
								</span>
								{{ line.about }}
							</span>
							<span
								v-if="line.href"
								class="lucide-chevron-right size-5 shrink-0 rtl:-scale-x-100"
								aria-hidden="true"
							/>
						</component>
					</li>
				</ul>
			</section>
			<Button
				v-if="place"
				size="lg"
				class="min-h-12 w-full"
				:label="place.label"
				@click="go(place.address)"
			/>
		</div>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed } from "vue";
import { useRouter } from "vue-router";

import AppSheet from "@/components/AppSheet.vue";
import { formatMoment } from "@/dates";
import { formatMoney } from "@/money";
import { __ } from "@/translate";

import { hasSeveralWeeks } from "../gate/gate";
import { staff } from "../staff";
import { getIncidentAddress, joinSome, LABELS, type CampNumber, type Row } from "./today";

const props = defineProps<{ list: CampNumber | { key: "checks"; count: number; rows: Row[] } }>();
const isOpen = defineModel<boolean>("open", { required: true });
const router = useRouter();

const title = computed(() =>
	props.list.key === "checks" ? __("Staff checks not complete") : LABELS[props.list.key]
);

const note = computed(() => {
	const { key, count, rows } = props.list;
	if (key === "missed_doses")
		return __("Only the nurse sees whose doses these are, because it is about their health.");
	if (key === "checks")
		return __("They are on duty in this camp week. The office sees which check is missing.");
	const staffThere = count - (rows?.length ?? 0);
	return staffThere ? __("Of the staff: {0}", [staffThere]) : "";
});

/** Where somebody can do something about it: a page of the staff app, or one of the office. */
const place = computed(() => {
	const isNurse = staff.data!.jobs.includes("Nurse");
	switch (props.list.key) {
		case "to_come":
			return { label: __("Open Arrive"), address: "/staff/arrive" };
		case "to_leave":
			return { label: __("Open Depart"), address: "/staff/depart" };
		case "missed_doses":
			return isNurse && { label: __("Open Med Pass"), address: "/staff/med-pass" };
		case "forms_missing":
			return {
				label: __("See What Is Missing"),
				address: "/desk/query-report/Camp Missing Items",
			};
		case "checks":
			return {
				label: __("See the Staff Checks"),
				address: "/desk/query-report/Camp Staff Clearance",
			};
		default:
			return undefined;
	}
});

const go = (address: string) =>
	address.startsWith("/desk") ? window.location.assign(address) : router.push(address);

function describe(row: Row): { title: string; about: string; href?: string } {
	if ("incident" in row)
		return {
			title: row.is_urgent ? __("Urgent: {0}", [row.incident_type]) : row.incident_type,
			about: join([
				row.people.length && joinSome(row.people),
				__("Reported by {0}", [row.reporter]),
				formatMoment(row.at),
			]),
			href: getIncidentAddress(row),
		};
	if ("household" in row)
		return {
			title: row.name,
			about: formatMoney(row.balance),
			href: `/desk/cmp-household/${row.household}`,
		};
	const isTimed = ["came", "left"].includes(props.list.key);
	return {
		title: row.name,
		about: join([
			row.position,
			row.cabin,
			(hasSeveralWeeks.value || props.list.key === "forms_missing") && row.session_title,
			isTimed && row.at && formatMoment(row.at),
		]),
	};
}

const join = (facts: unknown[]) => facts.filter(Boolean).join(" · ");

/** Campers and staff apart, where a list has both. */
const parts = computed(() => {
	const rows = props.list.rows ?? [];
	const isStaff = (row: Row) => "is_staff" in row && row.is_staff;
	return [
		{ title: __("Campers"), lines: rows.filter((row) => !isStaff(row)).map(describe) },
		{ title: __("Staff"), lines: rows.filter(isStaff).map(describe) },
	].filter((part) => part.lines.length);
});
</script>
