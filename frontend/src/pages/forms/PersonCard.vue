<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One person of the family, with each thing that the camp needs for them. -->
	<section
		class="overflow-hidden rounded-5 border border-outline-gray-3"
		:aria-labelledby="`${id}-name`"
	>
		<div class="flex items-center gap-3 px-4 py-4">
			<Avatar
				size="2xl"
				class="shrink-0"
				:label="person.first_name"
				:image="person.photo || undefined"
				aria-hidden="true"
			/>
			<div class="min-w-0">
				<h2 :id="`${id}-name`" class="break-words text-xl-semibold text-ink-gray-9">
					{{ person.first_name }}
				</h2>
				<StatusText
					v-if="person.ready"
					:label="__('Ready for camp')"
					icon="lucide-circle-check"
					ink="text-ink-green-8"
				/>
				<p v-else-if="open" class="text-base text-ink-gray-7">
					{{ __("{0} to do", [open]) }}
				</p>
				<p v-else-if="next" class="text-base text-ink-gray-7">
					{{ __("Nothing to do before {0}", [formatDay(next)]) }}
				</p>
				<p v-else-if="isAllDone" class="text-base text-ink-gray-7">
					{{ __("Nothing to do now") }}
				</p>
			</div>
		</div>
		<p
			v-if="whoDoesIt"
			class="border-t border-outline-gray-2 px-4 py-3 text-p-base text-ink-gray-7"
		>
			{{ whoDoesIt }}
		</p>
		<ul class="divide-y divide-outline-gray-2 border-t border-outline-gray-2">
			<li v-for="item in person.items" :key="item.key">
				<ItemRow :item="item" :has-weeks="hasWeeks" />
			</li>
		</ul>
	</section>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { computed, useId } from "vue";

import StatusText from "@/components/StatusText.vue";
import { formatDay } from "@/dates";
import { __ } from "@/translate";

import ItemRow from "./ItemRow.vue";
import { countOpen, needsCall, needsParent } from "./items";
import type { PersonForms } from "./types";

const props = defineProps<{ person: PersonForms }>();
const id = useId();

const open = computed(() => countOpen(props.person.items));
/** Without Ready for camp above, the camp needs more, of which this user reads nothing. */
const isAllDone = computed(() => props.person.items.every((item) => item.state === "Done"));
/** The first day for something that has to wait, when nobody has to do anything before it. */
const next = computed(() => {
	const { items } = props.person;
	if (needsParent(items) || needsCall(items)) return undefined;
	return items
		.map((item) => item.opens_on)
		.filter(Boolean)
		.sort()[0];
});
/** Who fills in the forms, for a user who cannot. */
const whoDoesIt = computed(() => {
	const { signs_alone, first_name, items } = props.person;
	if (signs_alone)
		return __("{0} is an adult and signs for themselves. The camp office can help.", [
			first_name,
		]);
	return needsParent(items) ? __("Please ask a parent or guardian to fill in these forms.") : "";
});
/** With more than one camp week, each form says for which one it is. */
const hasWeeks = computed(() => new Set(props.person.items.map((item) => item.session)).size > 1);
</script>
