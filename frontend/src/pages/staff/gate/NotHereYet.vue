<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The campers who are still to come, to tick from a bus or from a list on paper. -->
	<section class="mt-4" :aria-labelledby="titleId">
		<BackLink @back="emit('back')" />
		<h2 :id="titleId" class="text-xl-semibold text-ink-gray-9">{{ __("Not here yet") }}</h2>
		<p class="text-base text-ink-gray-7">{{ title }}</p>
		<StoppedList :stopped="stopped" />
		<LoadState :resource="waiting">
			<EmptyState
				v-if="!people.length"
				drawing="done"
				:title="__('Nobody is still to come')"
				:body="
					toConfirm
						? __('Registrations that the office has not confirmed yet: {0}', [
								toConfirm,
						  ])
						: __('Each camper with a confirmed place was checked in.')
				"
			/>
			<template v-else>
				<Button
					size="lg"
					variant="outline"
					class="mt-3 min-h-11"
					:label="
						isAllTicked ? __('Tick Nobody') : __('Tick All ({0})', [people.length])
					"
					@click="tickAll(!isAllTicked)"
				/>
				<div class="mt-3 space-y-2">
					<PickRow
						v-for="person in people"
						:key="person.registration"
						v-model="ticks[person.registration]"
						:label="person.name"
					>
						{{ person.cabin }}
					</PickRow>
				</div>
				<BottomAction class="mt-4">
					<p v-if="problem" role="alert" class="mb-2 text-base text-ink-red-7">
						{{ problem }}
					</p>
					<Button
						size="lg"
						variant="solid"
						class="min-h-12 w-full"
						:class="{ 'main-action': ticked.length }"
						:disabled="!ticked.length"
						:loading="isSending"
						:label="__('Check In ({0})', [ticked.length])"
						@click="send"
					/>
				</BottomAction>
			</template>
		</LoadState>
	</section>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { computed, reactive, ref, useId } from "vue";

import { getErrorText, useRead } from "@/api";
import BackLink from "@/components/BackLink.vue";
import BottomAction from "@/components/BottomAction.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PickRow from "@/components/PickRow.vue";
import { __ } from "@/translate";

import { useFresh } from "../useFresh";
import { useCheckIn } from "./gate";
import StoppedList from "./StoppedList.vue";
import type { Stopped, Waiting } from "./types";

const props = defineProps<{ session: string; title: string; toConfirm: number }>();
const emit = defineEmits<{ back: [] }>();

const titleId = useId();
const waiting = useRead<Waiting[]>("campit.arrive.get_not_here_yet", { session: props.session });
useFresh(() => waiting.reload());
const people = computed(() => waiting.data ?? []);
const ticks = reactive<Record<string, boolean>>({});
const ticked = computed(() => people.value.filter((person) => ticks[person.registration]));
const isAllTicked = computed(() => ticked.value.length === people.value.length);
const stopped = ref<Stopped[]>([]);
const problem = ref("");
const isSending = ref(false);
const checkIn = useCheckIn();

function tickAll(isTicked: boolean) {
	for (const person of people.value) ticks[person.registration] = isTicked;
}

async function send() {
	if (isSending.value) return;
	isSending.value = true;
	problem.value = "";
	try {
		const answer = await checkIn(ticked.value.map((person) => person.registration));
		stopped.value = answer.stopped;
		if (answer.arrived.length) toast.success(__("Checked in: {0}", [answer.arrived.length]));
		tickAll(false);
		await waiting.reload();
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
