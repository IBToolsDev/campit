<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A visit that is over. It opens with a tap, and nobody changes it. -->
	<details>
		<summary class="min-h-14 cursor-pointer py-3 text-p-base text-ink-gray-7">
			<span class="text-lg-medium text-ink-gray-9">{{ name }}</span>
			<span class="block">
				{{ [formatMoment(visit.visit_on), __(visit.outcome!)].join(" · ") }}
			</span>
		</summary>
		<dl class="space-y-2 pb-4 text-p-base">
			<div v-for="[label, text] in facts" :key="label">
				<dt class="text-ink-gray-7">{{ label }}</dt>
				<dd class="whitespace-pre-line break-words text-ink-gray-9">{{ text }}</dd>
			</div>
		</dl>
	</details>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import type { Visit } from "./visit";

const props = defineProps<{ visit: Visit; name: string }>();

const facts = computed(() => {
	const { visit } = props;
	const doses = visit.doses.map((dose) =>
		[dose.medication_name, __(dose.status), dose.given_on && formatMoment(dose.given_on)]
			.filter(Boolean)
			.join(" · ")
	);
	const call = [
		visit.parent_contacted_on && formatMoment(visit.parent_contacted_on),
		visit.parent_contact_notes,
	];
	return [
		[__("What was wrong"), visit.complaint],
		[__("What the nurse saw"), visit.assessment],
		[__("Temperature, pulse and more"), visit.vitals],
		[__("What the nurse did"), visit.treatment],
		[__("Medicines"), doses.join("\n")],
		[__("Call to the parent"), call.filter(Boolean).join(" · ")],
		[__("Seen by"), visit.seen_by],
	].filter(([, text]) => text) as [string, string][];
});
</script>
