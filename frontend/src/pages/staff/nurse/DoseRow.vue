<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One dose on the card of a camper: one tap for Given, and then what stands in the log. Both are equally high,
	     so that a second tap never meets the next camper. -->
	<div>
		<div class="flex items-start gap-2">
			<MedicineLabel :medicine="dose" class="flex-1">
				<p v-if="isLate" class="text-base-medium text-ink-red-8">
					{{ getPassMoment(dose, dose.due_on) }}
				</p>
				<p v-if="!recorded && dose.came_on">
					{{ __("At camp since {0}", [formatMoment(dose.came_on)]) }}
				</p>
				<p v-if="!recorded && dose.last_given">
					{{ __("Last given: {0}", [formatMoment(dose.last_given)]) }}
				</p>
				<p v-if="count !== null" :class="{ 'text-base-medium text-ink-red-8': isShort }">
					{{ count ? __("Left: {0}", [count]) : __("None left") }}
				</p>
				<p v-if="!dose.is_here" class="text-ink-amber-8">{{ __("Not at camp now") }}</p>
			</MedicineLabel>
			<MedicineMenu
				:medication="dose.medication"
				:name="dose.medication_name"
				:count-left="count"
				:count-per-dose="dose.count_per_dose"
				@changed="emit('changed')"
			/>
		</div>
		<div v-if="isDone" class="mt-3 flex min-h-12 items-center justify-between gap-3">
			<div class="min-w-0" role="status">
				<StatusText v-bind="LOOKS[recorded!.status]" />
				<p class="break-words text-p-base text-ink-gray-7">{{ who }}</p>
			</div>
			<Button
				size="lg"
				class="min-h-11 shrink-0"
				:label="__('Correct')"
				@click="isOpen = true"
			/>
		</div>
		<div v-else class="mt-3 grid grid-cols-2 gap-3">
			<Button
				variant="solid"
				size="lg"
				class="main-action min-h-12"
				:loading="isSending"
				:label="__('Given')"
				@click="give"
			/>
			<Button
				size="lg"
				class="min-h-12"
				:label="__('Something Else')"
				@click="isOpen = true"
			/>
		</div>
		<p v-if="problem" role="alert" class="mt-2 text-base text-ink-red-7">{{ problem }}</p>
		<DoseSheet
			v-model:open="isOpen"
			:about="[name, dose.medication_name, getPassMoment(dose, dose.due_on)].join(', ')"
			:recorded="recorded"
			:slot-of="slotOf"
			@saved="keep"
		/>
		<AskSheet :asked="asked" />
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText, Refusal } from "@/api";
import StatusText from "@/components/StatusText.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import AskSheet from "./AskSheet.vue";
import DoseSheet from "./DoseSheet.vue";
import MedicineLabel from "./MedicineLabel.vue";
import MedicineMenu from "./MedicineMenu.vue";
import { getPassMoment, isWaiting, type Answer, type Dose, type Status } from "./nurse";
import { useAsk } from "./useAsk";

const props = defineProps<{
	dose: Dose;
	/** The camper. */
	name: string;
	/** What the camp answered to a tap since the list was read. */
	answer?: Answer;
	/** Whether it stands in the list of what is late, from whichever day. */
	isLate?: boolean;
}>();
const emit = defineEmits<{ answered: [answer: Answer]; changed: [] }>();

const LOOKS: Record<Status, { label: string; icon: string; ink: string }> = {
	Given: { label: __("Given"), icon: "lucide-circle-check", ink: "text-ink-green-8" },
	Missed: { label: __("Missed"), icon: "lucide-circle-alert", ink: "text-ink-red-8" },
	Refused: { label: __("Refused"), icon: "lucide-circle-slash", ink: "text-ink-amber-8" },
	Held: { label: __("Held"), icon: "lucide-circle-pause", ink: "text-ink-amber-8" },
	"Not Needed": { label: __("Not Needed"), icon: "lucide-circle-minus", ink: "text-ink-gray-7" },
};

const { asked, isSending, send } = useAsk();
const isOpen = ref(false);
const problem = ref("");

const recorded = computed(() => props.answer?.recorded ?? props.dose.recorded);
const isDone = computed(() => !isWaiting(recorded.value));
const count = computed(() =>
	props.answer?.count_left === undefined ? props.dose.count_left : props.answer.count_left
);
const isShort = computed(
	() => count.value !== null && count.value < (props.dose.count_per_dose ?? 0)
);
const who = computed(() => {
	const { by, given_on, recorded_on, why } = recorded.value!;
	return [formatMoment(given_on ?? recorded_on), by, why].filter(Boolean).join(" · ");
});
const slotOf = computed(() => {
	const { medication, day, pass_time } = props.dose;
	return { medication, day, pass_time };
});

function keep(answer: Answer) {
	problem.value = "";
	emit("answered", answer);
}

async function give() {
	if (isSending.value) return;
	problem.value = "";
	try {
		const answer = await send<Answer>("campit.cmp_health.med_pass.record_dose", slotOf.value);
		if (answer) keep(answer);
	} catch (error) {
		// Somebody else was first.
		if (error instanceof Refusal && error.answer.recorded)
			keep({ recorded: error.answer.recorded });
		problem.value = getErrorText(error);
	}
}
</script>
