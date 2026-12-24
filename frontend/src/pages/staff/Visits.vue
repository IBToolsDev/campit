<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The visits to the health center: who is there now, and who was there in the last 24 hours. -->
	<PageBody :title="chosen ? __('Visit') : __('Visits')" class="!pb-0">
		<template v-if="chosen" #top>
			<button
				type="button"
				class="-ms-1 mb-1 inline-flex min-h-11 items-center gap-1 self-start pe-3 text-base-medium text-ink-gray-7"
				@click="chosen = undefined"
			>
				<span class="lucide-chevron-left size-5 rtl:-scale-x-100" aria-hidden="true" />
				{{ __("Back") }}
			</button>
		</template>
		<LoadState :resource="visits">
			<VisitForm
				v-if="chosen"
				:key="chosen.person"
				:person="chosen.person"
				:visit="visits.data!.open.find(({ visit }) => visit === chosen!.visit)"
				:reload="reload"
				@done="chosen = undefined"
			/>
			<template v-else>
				<section
					v-if="visits.data!.open.length"
					class="mt-4"
					:aria-labelledby="`${id}-open`"
				>
					<h2 :id="`${id}-open`" class="text-xl-semibold text-ink-gray-9">
						{{ __("In the Health Center") }}
					</h2>
					<ul class="mt-3 space-y-3">
						<li v-for="visit in visits.data!.open" :key="visit.visit">
							<button
								type="button"
								class="flex min-h-14 w-full items-center gap-3 rounded-6 border border-outline-gray-3 px-4 py-3 text-start hover:bg-surface-gray-2 active:bg-surface-gray-3"
								@click="chosen = visit"
							>
								<Avatar
									class="size-14 shrink-0 text-xl-medium"
									:label="people[visit.person].name"
									:image="people[visit.person].photo || undefined"
									aria-hidden="true"
								/>
								<span class="min-w-0 flex-1 break-words">
									<span class="block text-lg-medium text-ink-gray-9">
										{{ people[visit.person].name }}
									</span>
									<span class="line-clamp-2 text-p-base text-ink-gray-8">
										{{ visit.complaint }}
									</span>
									<span class="block text-p-base text-ink-gray-7">
										{{ __("Since {0}", [formatMoment(visit.visit_on)]) }}
									</span>
									<span
										v-if="!visit.is_here"
										class="block text-p-base text-ink-amber-8"
									>
										{{
											__("Not at camp now. Please write down how it ended.")
										}}
									</span>
								</span>
								<span
									class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
									aria-hidden="true"
								/>
							</button>
						</li>
					</ul>
				</section>
				<EmptyState
					v-else
					drawing="first-aid"
					:title="__('Nobody is in the health center')"
					:body="__('Add a visit when someone does not feel well or is hurt.')"
				/>
				<section
					v-if="visits.data!.closed.length"
					class="mt-8"
					:aria-labelledby="`${id}-closed`"
				>
					<h2 :id="`${id}-closed`" class="text-xl-semibold text-ink-gray-9">
						{{ __("In the Last 24 Hours") }}
					</h2>
					<ul class="mt-3 divide-y divide-outline-gray-2 border-y border-outline-gray-2">
						<li v-for="visit in visits.data!.closed" :key="visit.visit">
							<ClosedVisit :visit="visit" :name="people[visit.person].name" />
						</li>
					</ul>
				</section>
				<div class="h-6 shrink-0" />
				<BottomAction>
					<Button
						variant="solid"
						size="lg"
						class="main-action min-h-12 w-full"
						:label="__('New Visit')"
						@click="isPicking = true"
					/>
				</BottomAction>
			</template>
			<AppSheet v-model:open="isPicking" :title="__('Who Is It?')">
				<CamperPicker :campers="visits.data!.campers" @pick="begin" />
			</AppSheet>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed, ref, useId } from "vue";

import { useRead } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import BottomAction from "@/components/BottomAction.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import CamperPicker from "./nurse/CamperPicker.vue";
import ClosedVisit from "./nurse/ClosedVisit.vue";
import { useFresh, type Camper } from "./nurse/nurse";
import type { Visit } from "./nurse/visit";
import VisitForm from "./nurse/VisitForm.vue";

const id = useId();
/** What campit.cmp_health.visits.get_visits() answers. */
const visits = useRead<{
	open: Visit[];
	closed: Visit[];
	people: Record<string, Camper>;
	campers: { person: string; name: string; cabin: string | null }[];
}>("campit.cmp_health.visits.get_visits");
const people = computed(() => visits.data!.people);

/** The visit on the screen. A new one has no `visit` until the camp has it. */
const chosen = ref<{ person: string; visit?: string }>();
const isPicking = ref(false);
useFresh(() => chosen.value || visits.reload());

function begin(person: string) {
	isPicking.value = false;
	chosen.value = {
		person,
		visit: visits.data!.open.find((visit) => visit.person === person)?.visit,
	};
}

async function reload(visit: string) {
	await visits.reload();
	if (chosen.value) chosen.value = { ...chosen.value, visit };
}
</script>
