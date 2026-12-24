<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How far a form is: a word and an icon. -->
	<StatusText v-bind="STATES[state]" />
</template>

<script lang="ts">
import { __ } from "@/translate";

const STATES = {
	Missing: { label: __("Missing"), icon: "lucide-circle-dashed", ink: "text-ink-amber-8" },
	Expired: { label: __("Expired"), icon: "lucide-calendar-x", ink: "text-ink-amber-8" },
	"Needs Correction": {
		label: __("Needs Correction"),
		icon: "lucide-pencil-line",
		ink: "text-ink-red-7",
	},
	Done: { label: __("Done"), icon: "lucide-circle-check", ink: "text-ink-green-8" },
};
</script>

<script setup lang="ts">
import StatusText from "@/components/StatusText.vue";

import type { State } from "./types";

defineProps<{ state: State }>();
</script>
