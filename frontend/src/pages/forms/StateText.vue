<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How far a form or a staff check is: a word and an icon. -->
	<StatusText v-bind="(isCheck && CHECK_STATES[state]) || STATES[state]" />
</template>

<script lang="ts">
import { __ } from "@/translate";

import type { State } from "./types";

interface Look {
	label: string;
	icon: string;
	ink: string;
}

const NEEDED = { label: __("Needed"), icon: "lucide-circle-dashed", ink: "text-ink-amber-8" };
/** The camp does a staff check, so nobody reads that they missed one. */
const CHECK_STATES: Partial<Record<State, Look>> = { Missing: NEEDED, Expired: NEEDED };
const STATES: Record<State, Look> = {
	Missing: { label: __("Missing"), icon: "lucide-circle-dashed", ink: "text-ink-amber-8" },
	Expired: { label: __("Expired"), icon: "lucide-calendar-x", ink: "text-ink-amber-8" },
	"Needs Correction": {
		label: __("Needs Correction"),
		icon: "lucide-pencil-line",
		ink: "text-ink-red-7",
	},
	Done: { label: __("Done"), icon: "lucide-circle-check", ink: "text-ink-green-8" },
	Waiting: {
		label: __("The camp is working on it"),
		icon: "lucide-hourglass",
		ink: "text-ink-amber-8",
	},
	"Call the Camp": {
		label: __("Please call the camp."),
		icon: "lucide-phone",
		ink: "text-ink-amber-8",
	},
};
</script>

<script setup lang="ts">
import StatusText from "@/components/StatusText.vue";

defineProps<{ state: State; isCheck?: boolean }>();
</script>
