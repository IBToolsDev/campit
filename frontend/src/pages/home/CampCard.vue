<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One camper in one camp week: how it stands, and the one thing to do next. -->
	<article
		class="rounded-5 border border-outline-gray-3 px-4 py-4 text-base text-ink-gray-7"
		:class="{ 'bg-surface-gray-1': isCancelled }"
	>
		<div class="flex items-start gap-3">
			<Avatar
				size="2xl"
				class="shrink-0"
				:label="card.attendee_name"
				:image="card.photo || undefined"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<h2 class="text-lg-semibold text-ink-gray-9">{{ card.attendee_name }}</h2>
				<p>{{ card.session_title }}</p>
				<p>{{ formatDays(card.start_date, card.end_date) }}</p>
				<p v-if="card.position">{{ __("Serves as {0}", [card.position]) }}</p>
				<p v-if="card.travels_with">
					{{ __("Travels home with {0}", [card.travels_with]) }}
				</p>
				<StatusText
					class="mt-1.5"
					v-bind="STATUSES[card.hold_expires_on ? 'Held' : card.status]"
				/>
				<p v-if="isArrivalDay" class="text-ink-gray-9">
					{{ __("Camp starts today. Show the pass when you arrive.") }}
				</p>
				<p v-else-if="card.hold_expires_on">
					{{
						__("The camp keeps this place until {0}.", [
							formatMoment(card.hold_expires_on),
						])
					}}
				</p>
				<p v-else-if="card.note || NEXT[card.status]">
					{{ card.note || NEXT[card.status] }}
				</p>
			</div>
		</div>
		<PickupCode v-if="card.pickup_code" class="mt-3" :code="card.pickup_code" />
		<ToDo class="mt-3" :jobs="card.to_do" :name="card.attendee_name" />
		<div v-if="!isCancelled" class="mt-3 flex flex-wrap gap-2">
			<Button
				v-if="card.pay_at"
				size="lg"
				class="min-h-11"
				:variant="card.hold_expires_on ? 'solid' : 'subtle'"
				:class="{ 'main-action': card.hold_expires_on }"
				:route="card.pay_at"
				:aria-label="__('Pay for {0} in {1}', about)"
			>
				{{ __("Pay now") }}
			</Button>
			<!-- frappe-ui's own label would take the place of the longer name for a screen reader. -->
			<Button
				size="lg"
				class="min-h-11"
				:variant="isArrivalDay ? 'solid' : 'subtle'"
				:class="{ 'main-action': isArrivalDay }"
				:icon-left="hasPass ? 'lucide-qr-code' : undefined"
				:route="`/pass/${card.registration}`"
				:aria-label="
					hasPass
						? __('Show pass of {0} for {1}', about)
						: __('Details of {0} for {1}', about)
				"
			>
				{{ hasPass ? __("Show pass") : __("Details") }}
			</Button>
			<Button
				v-if="card.can_cancel"
				size="lg"
				variant="ghost"
				class="min-h-11"
				:aria-label="__('Cancel registration of {0} for {1}', about)"
				@click="emit('cancel')"
			>
				{{ __("Cancel registration") }}
			</Button>
		</div>
	</article>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed } from "vue";

import StatusText, { NEXT, STATUSES } from "@/components/StatusText.vue";
import { formatDays, formatMoment, getToday } from "@/dates";

import PickupCode from "./PickupCode.vue";
import ToDo from "./ToDo.vue";
import type { Card } from "./types";

const props = defineProps<{ card: Card }>();
const emit = defineEmits<{ cancel: [] }>();

const about = computed(() => [props.card.attendee_name, props.card.session_title]);
const isCancelled = computed(() => props.card.status === "Cancelled");
const hasPass = computed(() => props.card.status === "Confirmed");
const isArrivalDay = computed(() => hasPass.value && props.card.start_date === getToday());
</script>
