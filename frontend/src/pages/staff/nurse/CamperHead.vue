<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who it is, and what decides whether a dose is safe. It stands on each card, so that nobody has to look for
	     it. -->
	<div>
		<div class="flex items-center gap-4">
			<Avatar
				class="size-20 shrink-0 text-3xl-medium"
				:label="camper.name"
				:image="camper.photo || undefined"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<component :is="heading" class="break-words text-xl-semibold text-ink-gray-9">
					{{ camper.name }}
				</component>
				<p class="text-p-base text-ink-gray-7">
					{{
						[camper.age !== null && __("Age {0}", [camper.age]), note]
							.filter(Boolean)
							.join(" · ")
					}}
				</p>
				<slot />
			</div>
		</div>
		<div
			class="mt-3 rounded-5 px-3 py-2 text-p-base"
			:class="
				isSevere
					? 'bg-surface-red-2 text-ink-red-8'
					: isHarmless
					? 'bg-surface-gray-2 text-ink-gray-8'
					: 'bg-surface-amber-2 text-ink-amber-8'
			"
		>
			<p v-for="line in lines" :key="line.text" class="flex gap-2">
				<span class="mt-1 size-4 shrink-0" :class="line.icon" aria-hidden="true" />
				<span class="min-w-0 whitespace-pre-line break-words">{{ line.text }}</span>
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { computed } from "vue";

import { __ } from "@/translate";

import type { Camper } from "./nurse";

const props = withDefaults(
	defineProps<{
		camper: Camper;
		/** Such as the cabin. */
		note?: string | null;
		heading?: "h2" | "h3";
	}>(),
	{ heading: "h3" }
);

const words = computed(() => [props.camper, props.camper.before_change]);
/** Also when the family took it out since the nurse read it, until she reads it again. */
const needsEpinephrine = computed(() => words.value.some((said) => said.needs_epinephrine));
const isSevere = computed(
	() => needsEpinephrine.value || words.value.some((said) => said.allergy_severity === "Severe")
);
const named = computed(() =>
	words.value.map((said) => [said.allergies, said.food_allergies].filter(Boolean).join(" · "))
);
const isHarmless = computed(
	() =>
		props.camper.is_confirmed &&
		props.camper.has_allergies === false &&
		!Object.keys(props.camper.before_change).length
);

const lines = computed(() => {
	const { camper } = props;
	const [now, before] = named.value;
	const isKnown = camper.is_confirmed && camper.has_allergies !== null;
	const severity = camper.allergy_severity && __(camper.allergy_severity);
	return [
		now
			? {
					icon: "lucide-triangle-alert",
					text: severity
						? __("Allergies: {0} ({1})", [now, severity])
						: __("Allergies: {0}", [now]),
			  }
			: camper.has_allergies
			? {
					icon: "lucide-triangle-alert",
					text: __("Allergies, and the family did not say which"),
			  }
			: isKnown && { icon: "lucide-circle-check", text: __("No allergies") },
		needsEpinephrine.value && { icon: "lucide-syringe", text: __("Needs epinephrine") },
		before && {
			icon: "lucide-history",
			text: __("Before the family changed it: {0}", [before]),
		},
		!isKnown && {
			icon: "lucide-circle-help",
			text: __("Allergies not known: the family has not finished the health form"),
		},
	].filter(Boolean) as { icon: string; text: string }[];
});
</script>
