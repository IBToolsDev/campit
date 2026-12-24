<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How something stands: a word, with an icon in front for a quick look. -->
	<span class="inline-flex items-center gap-1.5 text-base-medium" :class="ink">
		<span class="size-4 shrink-0" :class="icon" aria-hidden="true" />{{ label }}
	</span>
</template>

<script lang="ts">
import { __ } from "@/translate";

/** The word, the icon and the color of each status of a registration. */
export const STATUSES = {
	Confirmed: {
		label: __("Confirmed"),
		icon: "lucide-circle-check",
		ink: "text-ink-green-8",
	},
	Pending: {
		label: __("Waits for the camp"),
		icon: "lucide-hourglass",
		ink: "text-ink-amber-8",
	},
	/** Pending as well, with a time until which the place waits for the payment. */
	Held: {
		label: __("Not paid yet"),
		icon: "lucide-hourglass",
		ink: "text-ink-amber-8",
	},
	Waitlisted: {
		label: __("On the waitlist"),
		icon: "lucide-list-ordered",
		ink: "text-ink-amber-8",
	},
	Cancelled: {
		label: __("Cancelled"),
		icon: "lucide-circle-x",
		ink: "text-ink-gray-7",
	},
};

/** What happens next, for those that wait. */
export const NEXT: Partial<Record<keyof typeof STATUSES, string>> = {
	Pending: __("The camp looks at it and then tells you."),
	Waitlisted: __(
		"Every place is taken. When it is your turn, you get a place and the camp tells you."
	),
};
</script>

<script setup lang="ts">
defineProps<{ label: string; icon: string; ink: string }>();
</script>
