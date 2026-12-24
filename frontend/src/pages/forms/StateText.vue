<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How far a form, a staff check or a deposit is: a word and an icon. -->
	<StatusText v-bind="{ ...STATES[state], ...(kind && OWN[kind]?.[state]) }" />
</template>

<script lang="ts">
import { __ } from "@/translate";

import type { Item, State } from "./types";

interface Look {
	label: string;
	icon: string;
	ink: string;
}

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
const NEEDED = { label: __("Needed"), icon: "lucide-circle-dashed" };
/** The camp does a staff check, so nobody reads that they missed one. And nobody fills in a deposit. */
const OWN: Partial<Record<Item["kind"], Partial<Record<State, Partial<Look>>>>> = {
	Check: { Missing: NEEDED, Expired: NEEDED },
	Deposit: { Missing: { label: __("Not paid yet") }, Done: { label: __("Paid") } },
};
</script>

<script setup lang="ts">
import StatusText from "@/components/StatusText.vue";

defineProps<{ state: State; kind?: Item["kind"] }>();
</script>
