<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The stays that a day camp left open on an earlier day. A Camp Manager ends them, all with one reason. -->
	<LateList
		:title="__('Not released on an earlier day')"
		:about="
			__(
				'The camp does not know who came for these campers. A Camp Manager finds out, and then ends it here.'
			)
		"
		:stays="stays"
		@open="emit('open', $event)"
	>
		<Button
			v-if="isManager"
			size="lg"
			variant="outline"
			class="mb-1 mt-2 min-h-12 w-full"
			:label="__('They Went Home')"
			@click="ask"
		/>
		<ReasonSheet
			v-model:open="isAsking"
			:title="__('Did they all go home?')"
			:action="__('They Went Home ({0})', [ticked.length])"
			:is-disabled="!ticked.length"
			:send="end"
		>
			<p class="text-p-lg text-ink-gray-7">
				{{ __("Call the parents first, and write down what they said.") }}
			</p>
			<div class="space-y-2">
				<PickRow
					v-for="stay in stays"
					:key="stay.check_in"
					v-model="ticks[stay.check_in]"
					:label="stay.name"
				>
					{{ __("since {0}", [formatMoment(stay.since)]) }}
				</PickRow>
			</div>
		</ReasonSheet>
	</LateList>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { computed, reactive, ref } from "vue";

import { post } from "@/api";
import PickRow from "@/components/PickRow.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import { isManager } from "./gate";
import LateList from "./LateList.vue";
import ReasonSheet from "./ReasonSheet.vue";
import type { Stay } from "./types";

const props = defineProps<{ stays: Stay[] }>();
const emit = defineEmits<{ open: [name: string]; changed: [] }>();

const isAsking = ref(false);
const ticks = reactive<Record<string, boolean>>({});
const ticked = computed(() => props.stays.filter((stay) => ticks[stay.check_in]));

/** Nobody has a tick at first, because the camp has to ask about each one. */
function ask() {
	for (const stay of props.stays) ticks[stay.check_in] = false;
	isAsking.value = true;
}

async function end(reason: string) {
	const check_ins = ticked.value.map((stay) => stay.check_in);
	await post("campit.depart.end_stays", { check_ins, reason });
	toast.success(__("Saved"));
	emit("changed");
}
</script>
