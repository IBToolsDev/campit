<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A health form that was finished for an earlier season: all of it on one screen, and each part can change. -->
	<div class="space-y-8">
		<p class="text-p-lg text-ink-gray-7">
			{{ __("Finished: {0}", [formatDay(form.confirmed_on!)]) }}<br />
			{{ __("Look at everything once more for this season.") }}
		</p>
		<section v-for="[step, title] in PARTS" :key="step">
			<div class="flex items-center justify-between gap-3">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ title }}</h2>
				<RouterLink
					:to="getRoute(step)"
					class="inline-flex min-h-11 items-center text-base-medium text-ink-gray-7 underline underline-offset-4"
					:aria-label="__('Change: {0}', [title])"
				>
					{{ __("Change") }}
				</RouterLink>
			</div>
			<AnswerList :rows="getStepRows(step, form)" />
			<div v-if="step === 'health' && form.medications.length" class="mt-5">
				<h3 class="mb-3 text-lg-semibold text-ink-gray-9">
					{{ __("Does {0} still take these?", [form.person.first_name]) }}
				</h3>
				<MedicineList
					v-slot="{ medicine }"
					:medicines="form.medications"
					:names="form.medication_names"
					:save="health.saveMedicine"
					:remove="health.removeMedicine"
				>
					<StillTaken
						:medicine="medicine"
						:is-taken="taken.has(medicine.medication)"
						:error="taken.has(medicine.medication) ? '' : errors[medicine.medication]"
						:remove="() => drop(medicine)"
						@keep="taken.add(medicine.medication)"
					/>
				</MedicineList>
			</div>
		</section>
	</div>
</template>

<script setup lang="ts">
import { toast } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText } from "@/api";
import { formatDay } from "@/dates";
import AnswerList from "@/forms/AnswerList.vue";
import { __ } from "@/translate";

import MedicineList from "./MedicineList.vue";
import { getStepRows, PARTS, type StepName } from "./steps";
import StillTaken from "./StillTaken.vue";
import type { Medicine } from "./types";
import type { useHealthForm } from "./useHealthForm";

const props = defineProps<{
	health: ReturnType<typeof useHealthForm>;
	getRoute: (step: StepName) => string;
}>();
// The page behind this one waits for the form.
const form = computed(() => props.health.form.value!);
const { taken } = props.health;

const errors = ref<Record<string, string>>({});

/** Off the list at once. The toast says so, because the medicine is gone from the screen. */
async function drop({ medication, medication_name }: Medicine) {
	try {
		await props.health.removeMedicine(medication);
		toast.success(__("{0} is off the list.", [medication_name]));
	} catch (error) {
		errors.value = { ...errors.value, [medication]: getErrorText(error) };
	}
}

defineExpose({
	/** Mark each medicine without an answer. True when there is none. */
	check(): boolean {
		const open = form.value.medications.filter(({ medication }) => !taken.has(medication));
		errors.value = Object.fromEntries(
			open.map(({ medication }) => [
				medication,
				__("Please say whether this is still taken."),
			])
		);
		return !open.length;
	},
});
</script>
