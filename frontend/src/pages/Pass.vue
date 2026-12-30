<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One camper in one camp week, with the family pass that the gate scans. -->
	<LoadState :resource="pass">
		<PageBody v-if="camper" :title="camper.attendee_name">
			<template #top>
				<BackLink to="/" />
				<Avatar
					class="mb-3"
					:class="{ 'size-24': camper.photo }"
					size="3xl"
					:label="camper.attendee_name"
					:image="camper.photo || undefined"
					aria-hidden="true"
				/>
			</template>
			<p class="mt-1 text-xl-medium text-ink-gray-8">{{ camper.session_title }}</p>
			<StatusText
				class="mt-2"
				v-bind="STATUSES[camper.hold_expires_on ? 'Held' : camper.status]"
			/>
			<p v-if="next" class="mt-1 text-p-lg text-ink-gray-7">{{ next }}</p>

			<PickupCode v-if="camper.pickup_code" class="mt-3" :code="camper.pickup_code" />
			<ToDo class="mt-2" :jobs="camper.to_do" :name="camper.attendee_name" />

			<figure v-if="camper.qr_code" class="mt-6 text-center">
				<!-- White in the dark mode too, or a scanner does not read it. -->
				<img
					:src="camper.qr_code"
					:alt="
						__('The pass of {0}, a code that the camp scans', [camper.attendee_name])
					"
					class="mx-auto w-64 max-w-full rounded-5 border border-outline-gray-3 bg-[#ffffff] p-4"
				/>
				<figcaption class="mt-3 text-p-lg text-ink-gray-7">
					{{ __("Show this pass when you arrive at camp.") }}
				</figcaption>
			</figure>

			<dl class="mt-6 divide-y divide-outline-gray-2 border-y border-outline-gray-2 text-lg">
				<div v-for="[name, value] in facts" :key="name" class="flex gap-4 py-3">
					<dt class="w-24 shrink-0 text-ink-gray-6">{{ name }}</dt>
					<dd class="min-w-0 text-ink-gray-9">{{ value }}</dd>
				</div>
			</dl>
			<Button
				v-if="camper.can_cancel"
				size="lg"
				variant="outline"
				class="mt-6 min-h-11 self-start"
				:label="__('Cancel registration')"
				@click="isAsking = true"
			/>
			<CancelSheet
				v-model:open="isAsking"
				:card="camper"
				:reasons="camper.cancel_reasons"
				@cancelled="router.push('/')"
			/>
		</PageBody>
	</LoadState>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useRead } from "@/api";
import BackLink from "@/components/BackLink.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText, { NEXT, STATUSES } from "@/components/StatusText.vue";
import { formatDay, formatMoment, formatTime } from "@/dates";
import { __ } from "@/translate";

import CancelSheet from "./home/CancelSheet.vue";
import PickupCode from "./home/PickupCode.vue";
import ToDo from "./home/ToDo.vue";
import type { Pass } from "./home/types";

const router = useRouter();
const registration = useRoute().params.registration as string;
const pass = useRead<Pass>("campit.home.get_pass", { registration });
const camper = computed(() => pass.data);
const isAsking = ref(false);
const next = computed(() => {
	const { hold_expires_on: until, status } = camper.value!;
	return until
		? __("The camp keeps this place until {0}.", [formatMoment(until)])
		: NEXT[status];
});

const getMoment = (day: string, time: string | null) =>
	time ? __("{0}, {1}", [formatDay(day), formatTime(time)]) : formatDay(day);

const facts = computed(() => {
	const {
		start_date,
		start_time,
		end_date,
		end_time,
		selection,
		position,
		items,
		travels_with,
	} = camper.value!;
	return [
		[__("Arrive"), getMoment(start_date, start_time)],
		[__("Leave"), getMoment(end_date, end_time)],
		[__("Way home"), travels_with && __("With {0}", [travels_with])],
		[position ? __("Position") : __("Comes as"), selection],
		[__("Extras"), items.join(", ")],
	].filter(([, value]) => value) as [string, string][];
});
</script>
