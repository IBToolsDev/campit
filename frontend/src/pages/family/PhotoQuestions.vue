<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One question for each child. An answer saves at once. -->
	<section v-if="asked.length" :aria-label="__('Photos from camp')">
		<h2 class="mb-1 text-xl-semibold text-ink-gray-9">{{ __("Photos from camp") }}</h2>
		<p class="mb-3 text-p-lg text-ink-gray-6">
			{{ __("Such as on the camp's website, or in a slide show.") }}
		</p>
		<div class="space-y-5">
			<ChoiceField
				v-for="child in asked"
				:key="child.name"
				:label="__('May the camp use photos of {0}?', [child.first_name])"
				:choices="CHOICES"
				:model-value="child.photo_permission || ''"
				@update:model-value="answer(child, $event)"
			/>
		</div>
	</section>
</template>

<script setup lang="ts">
import { toast } from "frappe-ui";
import { computed } from "vue";

import { getErrorText, useChange } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import { __ } from "@/translate";

import type { Person } from "./types";

const props = defineProps<{ children: Person[] }>();
const asked = computed(() => props.children.filter((child) => child.can_edit));

const CHOICES = [
	{ value: "Allowed", label: __("Yes") },
	{ value: "Not Allowed", label: __("No") },
];

const { submit } = useChange<Person, { person: string; photo_permission: string }>(
	"campit.family.save_person"
);

/** One after the other, so that the last tap wins. */
let last = Promise.resolve();

function answer(child: Person, photo_permission: string) {
	const before = child.photo_permission;
	child.photo_permission = photo_permission;
	last = last.then(async () => {
		try {
			await submit({ person: child.name, photo_permission });
			toast.success(__("Saved"));
		} catch (error) {
			child.photo_permission = before;
			toast.error(getErrorText(error));
		}
	});
}
</script>
