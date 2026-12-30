<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The camp takes a medicine: how many there are, and at which pass the camper gets it for the first time here. -->
	<form class="space-y-5" novalidate @submit.prevent="submit">
		<MedicineLabel :medicine="medicine">
			<p v-if="times">{{ times }}</p>
		</MedicineLabel>
		<TextInput
			v-model="count"
			inputmode="decimal"
			autocomplete="off"
			:label="__('How many are there?')"
			:description="__('Leave it empty for a cream or anything else that you do not count.')"
		/>
		<TextInput
			v-if="count.trim()"
			v-model="perDose"
			inputmode="decimal"
			autocomplete="off"
			:label="__('How many at once?')"
			:description="__('Such as 0.5 for half a tablet.')"
		/>
		<ChoiceField
			v-if="firstDoses.length"
			v-model="first"
			required
			:label="__('First dose at camp')"
			:description="__('Ask the parent what the camper had at home today.')"
			:choices="getFirstDoses(firstDoses)"
		/>
		<p v-if="firstDoses.length && !hasHours" class="text-p-base text-ink-gray-7">
			{{
				__(
					"This day camp has no start time. After the first dose, Campit shows this medicine only when the camper is here at its time."
				)
			}}
		</p>
		<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
		<Button
			type="submit"
			variant="solid"
			size="lg"
			class="main-action min-h-12 w-full"
			:loading="isSending"
			:label="__('Accept')"
		/>
		<Button
			size="lg"
			variant="ghost"
			class="min-h-11 w-full"
			:label="__('Go back')"
			@click="emit('back')"
		/>
	</form>
</template>

<script setup lang="ts">
import { Button, TextInput } from "frappe-ui";
import { ref } from "vue";

import { getErrorText } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import { __ } from "@/translate";

import MedicineLabel from "./MedicineLabel.vue";
import type { FirstDose, Label } from "./nurse";
import { getFirstDoses } from "./useAsk";

const props = defineProps<{
	medicine: Label;
	/** When the family wants it given. */
	times: string;
	firstDoses: FirstDose[];
	/** Not at a day camp without a start time. */
	hasHours: boolean;
	accept: (answers: Record<string, unknown>) => Promise<unknown>;
	isSending: boolean;
}>();
const emit = defineEmits<{ back: [] }>();

const count = ref("");
const perDose = ref("1");
const first = ref(props.firstDoses.find((dose) => dose.is_next)?.first_dose_on ?? "");
const problem = ref("");

async function submit() {
	problem.value = "";
	try {
		await props.accept({
			count_received: count.value,
			count_per_dose: perDose.value,
			first_dose_on: first.value || null,
		});
	} catch (error) {
		problem.value = getErrorText(error);
	}
}
</script>
