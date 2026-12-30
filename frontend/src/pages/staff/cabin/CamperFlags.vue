<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What a counselor must know about the health of a camper, in the words of the family and of the nurse. -->
	<section :aria-label="__('What you need to know')">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("What you need to know") }}</h2>
		<p
			v-if="needsEpinephrine(flags)"
			class="mt-3 flex gap-2 rounded-5 bg-surface-red-2 px-4 py-3 text-p-lg text-ink-red-8"
		>
			<span class="lucide-syringe mt-1 size-5 shrink-0" aria-hidden="true" />
			{{ __("Needs an epinephrine injection, such as an EpiPen, for a severe reaction.") }}
		</p>
		<p
			v-if="!flags.is_confirmed"
			class="mt-3 rounded-5 bg-surface-amber-2 px-4 py-3 text-p-lg text-ink-amber-8"
		>
			{{
				__(
					"The family has not finished the health form. Ask the camp office about allergies."
				)
			}}
		</p>
		<dl class="mt-3 divide-y divide-outline-gray-2 border-y border-outline-gray-2 text-p-lg">
			<div v-for="fact in facts" :key="fact.label" class="py-3">
				<dt class="text-p-base text-ink-gray-7">{{ fact.label }}</dt>
				<dd class="whitespace-pre-line break-words text-ink-gray-9">{{ fact.text }}</dd>
				<dd v-if="fact.before" class="break-words text-p-base text-ink-amber-8">
					{{ __("Before the family changed it: {0}", [fact.before]) }}
				</dd>
			</div>
		</dl>
	</section>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { __ } from "@/translate";

import { hasAllergy, isKnown, needsEpinephrine } from "../allergies";
import type { Flags } from "./camper";

const props = defineProps<{ flags: Flags }>();

const toText = (value: string | boolean | null | undefined): string =>
	typeof value === "boolean" ? (value ? __("Yes") : __("No")) : value ? __(value) : "";

/** What stands under Allergies when the family named none. */
function getAllergyText(flags: Flags): string {
	if (hasAllergy(flags)) return __("The family did not say which.");
	return isKnown(flags) ? __("None") : __("Not known");
}

const facts = computed(() => {
	const { flags } = props;
	const words = (
		[
			["allergies", __("Allergies")],
			["food_allergies", __("Food allergies")],
			["allergy_severity", __("How severe")],
			["needs_epinephrine", __("Epinephrine")],
			["diet", __("Diet")],
		] as const
	).map(([field, label]) => ({
		label,
		text: toText(flags[field]),
		before: toText(flags.before_change[field]),
	}));
	const shown = [
		// The red box says already that they need epinephrine.
		...words.filter(({ label, text, before }) =>
			label === __("Epinephrine") ? before : text || before
		),
		{
			label: __("Activity limits"),
			text: [
				flags.staff_activity_limits,
				flags.ask_nurse && __("Ask the nurse about activity limits."),
			]
				.filter(Boolean)
				.join("\n"),
			before: "",
		},
		{ label: __("Note from the nurse"), text: flags.staff_note || "", before: "" },
	].filter(({ text, before }) => text || before);
	const isNamed = [flags, flags.before_change].some(
		(words) => words.allergies || words.food_allergies
	);
	if (!isNamed)
		shown.unshift({ label: __("Allergies"), text: getAllergyText(flags), before: "" });
	return shown;
});
</script>
