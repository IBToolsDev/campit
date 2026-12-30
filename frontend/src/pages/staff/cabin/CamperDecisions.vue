<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the counselor wrote down about the faith of a camper. Another counselor does not see it. -->
	<section :aria-label="__('Decisions')">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Decisions") }}</h2>
		<ul v-if="own.length" class="mt-2 divide-y divide-outline-gray-2">
			<li v-for="(decision, number) in own" :key="number" class="py-3">
				<p class="flex justify-between gap-3 text-lg-medium text-ink-gray-9">
					{{ __(decision.decision_type) }}
					<span class="shrink-0 text-base text-ink-gray-7">
						{{ formatDay(decision.decided_on) }}
					</span>
				</p>
				<p
					v-if="decision.notes"
					class="whitespace-pre-line break-words text-p-base text-ink-gray-7"
				>
					{{ decision.notes }}
				</p>
			</li>
		</ul>
		<p v-else class="mt-1 text-p-lg text-ink-gray-7">
			{{ __("Write it down when {0} makes a decision for Christ.", [camper.first_name]) }}
		</p>
		<Button
			size="lg"
			class="mt-3 min-h-11"
			icon-left="lucide-plus"
			:label="__('Record a Decision')"
			@click="isOpen = true"
		/>
		<DecisionSheet v-model:open="isOpen" :camper="camper" @saved="decisions.reload()" />
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import { useRead } from "@/api";
import { formatDay } from "@/dates";
import { __ } from "@/translate";

import type { Camper } from "./camper";
import DecisionSheet from "./DecisionSheet.vue";

const props = defineProps<{ camper: Camper }>();

interface Decision {
	registration: string;
	decision_type: string;
	decided_on: string;
	notes: string | null;
}
const decisions = useRead<Decision[]>("campit.decisions.get_decisions");
const own = computed(
	() =>
		decisions.data?.filter(({ registration }) => registration === props.camper.registration) ??
		[]
);
const isOpen = ref(false);
</script>
