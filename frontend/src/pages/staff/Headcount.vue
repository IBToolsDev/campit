<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A tap for each face that the counselor sees. Nothing of it is stored, besides a report that someone is
	     missing. -->
	<PageBody :title="__('Headcount')" class="!pb-0">
		<template #top>
			<BackLink to="/staff/cabin" />
		</template>
		<LoadState :resource="cabin">
			<EmptyState
				v-if="counted"
				role="status"
				drawing="done"
				:title="__('Everyone is here')"
				:body="__('{0} of {0}, at {1}', [counted.number, counted.at])"
			>
				<Button
					size="lg"
					class="min-h-11"
					:label="__('Count Again')"
					@click="countAgain"
				/>
			</EmptyState>
			<template v-else>
				<p class="mt-1 text-p-lg text-ink-gray-7">
					<template v-if="expected.length">
						{{ __("Tap each camper you see.") }}
						<span role="status" class="text-lg-semibold text-ink-gray-9">
							{{ __("{0} of {1}", [seen.length, expected.length]) }}
						</span>
					</template>
					<template v-else>{{ __("None of your campers is at camp now.") }}</template>
				</p>
				<p v-if="countsEveryone" class="mt-2 text-p-lg text-ink-amber-8">
					{{
						__(
							"Nobody of this camp week is checked in, so this counts everyone in the cabin."
						)
					}}
				</p>
				<ul class="mt-4 grid grid-cols-3 gap-2 sm:grid-cols-5">
					<li v-for="camper in expected" :key="camper.registration">
						<label
							class="face relative flex h-full cursor-pointer flex-col items-center gap-1 rounded-5 border border-outline-gray-3 px-1 py-2 text-center"
						>
							<input
								v-model="ticked"
								type="checkbox"
								class="absolute end-1.5 top-1.5 size-6 rounded-full border-outline-gray-5 bg-surface-base text-accent"
								:value="camper.registration"
							/>
							<PersonPhoto
								class="size-16"
								:name="camper.first_name"
								:photo="getPhoto(camper)"
							/>
							<span class="w-full text-base-medium leading-tight text-ink-gray-9">
								<span class="block break-words">{{ camper.first_name }}</span>
								<span class="block truncate text-ink-gray-7">{{
									camper.last_name
								}}</span>
							</span>
						</label>
					</li>
				</ul>
				<section v-if="elsewhere.length" class="mt-6" :aria-label="__('Not in the count')">
					<h2 class="text-lg-semibold text-ink-gray-9">{{ __("Not in the count") }}</h2>
					<ul class="mt-1 divide-y divide-outline-gray-2">
						<li
							v-for="camper in elsewhere"
							:key="camper.registration"
							class="flex min-h-11 flex-wrap items-center justify-between gap-x-4 py-2 text-lg text-ink-gray-9"
						>
							{{ getName(camper) }}
							<StatusText v-bind="PLACES[camper.place as keyof typeof PLACES]" />
						</li>
					</ul>
				</section>
				<BottomAction class="mt-6 flex gap-2">
					<Button
						size="lg"
						variant="outline"
						theme="red"
						class="stop-action min-h-12 flex-1"
						:label="__('Report Missing')"
						@click="isReporting = true"
					/>
					<Button
						v-if="isComplete"
						variant="solid"
						size="lg"
						class="main-action min-h-12 flex-1"
						:label="__('Everyone Is Here')"
						@click="finish"
					/>
				</BottomAction>
				<MissingSheet
					v-model:open="isReporting"
					:campers="[...notSeen, ...elsewhere, ...seen]"
					:guess="notSeen.length === 1 ? notSeen[0] : undefined"
					:phone="cabin.data!.camp_phone"
				/>
			</template>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref, watch } from "vue";

import BackLink from "@/components/BackLink.vue";
import BottomAction from "@/components/BottomAction.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText from "@/components/StatusText.vue";
import { formatTime } from "@/dates";
import { __ } from "@/translate";

import { getName, getPhoto, PLACES, useCabin, type Camper } from "./cabin/camper";
import MissingSheet from "./cabin/MissingSheet.vue";
import PersonPhoto from "./PersonPhoto.vue";

const cabin = useCabin();
const campers = computed(() => cabin.data?.weeks.flatMap((week) => week.campers) ?? []);
/** Without a place nobody knows better: this camp does not use Arrive, or nobody has come yet. */
const isExpected = ({ place }: Camper) => !place || place === "here";
const expected = computed(() => campers.value.filter(isExpected));
const elsewhere = computed(() => campers.value.filter((camper) => !isExpected(camper)));
const countsEveryone = computed(() => campers.value.some(({ place }) => !place));

/** The registrations that the counselor tapped. */
const ticked = ref<string[]>([]);
const isTicked = ({ registration }: { registration: string }) =>
	ticked.value.includes(registration);
const seen = computed(() => expected.value.filter(isTicked));
const notSeen = computed(() => expected.value.filter((camper) => !isTicked(camper)));
const isComplete = computed(() => !!expected.value.length && !notSeen.value.length);

const isReporting = ref(false);
/** How many were there when everyone was, and when that was, such as "9:41 PM". */
const counted = ref<{ number: number; at: string } | null>(null);

function finish() {
	const at = formatTime(new Date().toTimeString().slice(0, 5));
	counted.value = { number: expected.value.length, at };
}

// Someone arrived after the count, and nobody has seen them.
watch(notSeen, (campers) => {
	if (campers.length) counted.value = null;
});

function countAgain() {
	counted.value = null;
	ticked.value = [];
	cabin.reload();
}
</script>

<style>
.face:has(:checked) {
	border-color: var(--accent);
	box-shadow: inset 0 0 0 1px var(--accent);
}
.face:has(:focus-visible) {
	outline: var(--focus-outline-default);
	outline-offset: 2px;
}
.face input:focus {
	outline: none;
	box-shadow: none;
}
</style>
