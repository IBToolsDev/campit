<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One camper with what they take at a pass. -->
	<article class="mt-3 rounded-6 border p-4" :aria-label="camper.name">
		<CamperHead :camper="camper" :note="isLate ? doses[0].cabin : undefined" />
		<div class="mt-3 divide-y divide-outline-gray-2">
			<DoseRow
				v-for="dose in doses"
				:key="`${dose.medication} ${dose.day} ${dose.pass_time}`"
				class="py-3 last:pb-0"
				:dose="dose"
				:name="camper.name"
				:answer="getAnswer(dose)"
				:is-late="isLate"
				@answered="emit('answered', dose, $event)"
				@changed="emit('changed')"
			/>
		</div>
	</article>
</template>

<script setup lang="ts">
import CamperHead from "./CamperHead.vue";
import DoseRow from "./DoseRow.vue";
import type { Answer, Camper, Dose } from "./nurse";

defineProps<{
	camper: Camper;
	doses: Dose[];
	getAnswer: (dose: Dose) => Answer | undefined;
	/** In the list of what is late, which has campers of each cabin and doses of each pass. */
	isLate?: boolean;
}>();
const emit = defineEmits<{ answered: [dose: Dose, answer: Answer]; changed: [] }>();
</script>
