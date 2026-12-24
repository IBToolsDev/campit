<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The own campers of a counselor, with what nobody may forget about each of them. -->
	<PageBody :title="title" class="!pb-0">
		<LoadState :resource="cabin">
			<EmptyState
				v-if="!campers.length"
				drawing="bunk"
				:title="hasCabin ? __('Nobody is in your cabin yet') : __('You have no cabin yet')"
				:body="
					hasCabin
						? __('The campers show here as soon as the office gives them a place.')
						: __('Ask the office to give you a cabin')
				"
			>
				<Button
					size="lg"
					class="min-h-11"
					icon-left="lucide-waves"
					route="/staff/swim-levels"
					:label="__('Swim Levels')"
				/>
			</EmptyState>
			<template v-else>
				<section
					v-for="week in shown"
					:key="week.session"
					class="mt-5"
					:aria-label="week.cabin"
				>
					<h2 v-if="shown.length > 1" class="mb-3 text-xl-semibold text-ink-gray-9">
						{{ week.cabin }}
					</h2>
					<ul
						class="divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
					>
						<li v-for="camper in week.campers" :key="camper.registration">
							<RouterLink
								:to="`/staff/camper/${camper.registration}`"
								class="flex min-h-16 items-center gap-3 px-4 py-3 hover:bg-surface-gray-2 active:bg-surface-gray-3"
							>
								<Avatar
									class="size-14 shrink-0 text-xl-medium"
									:label="camper.first_name"
									:image="getPhoto(camper)"
									aria-hidden="true"
								/>
								<span class="min-w-0 flex-1">
									<span class="flex items-baseline justify-between gap-2">
										<span
											class="min-w-0 break-words text-lg-medium text-ink-gray-9"
										>
											{{ getName(camper) }}
										</span>
										<span class="shrink-0 text-base text-ink-gray-7">
											{{ getAge(camper) }}
										</span>
									</span>
									<span class="mt-1 flex flex-wrap gap-x-3 gap-y-1">
										<StatusText
											v-for="mark in getMarks(camper)"
											:key="mark.icon"
											v-bind="mark"
										/>
									</span>
								</span>
								<span
									class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
									aria-hidden="true"
								/>
							</RouterLink>
						</li>
					</ul>
				</section>
				<Button
					size="lg"
					class="my-5 min-h-11 self-start"
					icon-left="lucide-waves"
					route="/staff/swim-levels"
					:label="__('Swim Levels')"
				/>
				<BottomAction>
					<Button
						variant="solid"
						size="lg"
						class="main-action min-h-12 w-full"
						route="/staff/headcount"
						:label="__('Headcount')"
					/>
				</BottomAction>
			</template>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed } from "vue";

import BottomAction from "@/components/BottomAction.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText from "@/components/StatusText.vue";
import { __ } from "@/translate";

import { getMarks, getName, getPhoto, useCabin, type Camper } from "./cabin/camper";
import { staff, weeks } from "./staff";

const cabin = useCabin();
const hasCabin = computed(() => weeks.value.some((week) => week.cabin));
/** The camp weeks in which the counselor has campers: almost always one. */
const shown = computed(() => cabin.data?.weeks.filter((week) => week.campers.length) ?? []);
const campers = computed(() => shown.value.flatMap((week) => week.campers));

const title = computed(() => {
	const names = weeks.value.map((week) => week.cabin).filter(Boolean);
	return names.length === 1 ? names[0]! : staff.data!.cabin_label;
});

const getAge = ({ age }: Camper): string => (age === null ? "" : __("Age {0}", [age]));
</script>
