<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What a camper showed in the water. A tap stores it. -->
	<ChoiceField
		v-model="chosen"
		:label="__('Swim level')"
		:description="description"
		:choices="LEVELS"
		:error="problem"
	/>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";

import { getErrorText } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import { __ } from "@/translate";

const props = defineProps<{
	registration: string;
	level: string | null;
	description?: string;
	/** Store it. A function and no event, because the sheet can be closed before the camp answers. */
	save: (registration: string, level: string) => Promise<unknown>;
}>();

/** As in the field Swim Level of a registration. An empty one is Not Tested. */
const LEVELS = [
	{ value: "Swimmer", label: __("Swimmer") },
	{ value: "Beginner", label: __("Beginner") },
	{ value: "Non-Swimmer", label: __("Non-Swimmer") },
	{ value: "", label: __("Not Tested") },
];

const problem = ref("");
/** What the counselor tapped, until the camp has it. */
const tapped = ref<string>();
const chosen = computed({ get: () => tapped.value ?? props.level ?? "", set: choose });

/** One after the other, so that the last tap counts. */
let last = Promise.resolve();
function choose(level: string) {
	const { registration } = props;
	tapped.value = level;
	last = last.then(() => send(registration, level));
}

async function send(registration: string, level: string) {
	problem.value = "";
	try {
		await props.save(registration, level);
	} catch (error) {
		problem.value = getErrorText(error);
	}
	if (tapped.value === level) tapped.value = undefined;
}
</script>
