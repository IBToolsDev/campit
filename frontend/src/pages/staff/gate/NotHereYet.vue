<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The campers who are still to come, to tick from a bus or from a list on paper. -->
	<section class="mt-4" :aria-labelledby="titleId">
		<button
			type="button"
			class="-ms-1 mb-1 inline-flex min-h-11 items-center gap-1 pe-3 text-base-medium text-ink-gray-7"
			@click="emit('back')"
		>
			<span class="lucide-chevron-left size-5 rtl:-scale-x-100" aria-hidden="true" />
			{{ __("Back") }}
		</button>
		<h2 :id="titleId" class="text-xl-semibold text-ink-gray-9">{{ __("Not here yet") }}</h2>
		<p class="text-base text-ink-gray-7">{{ title }}</p>
		<StoppedList :stopped="stopped" />
		<LoadState :resource="waiting">
			<p v-if="!people.length" class="mt-4 text-p-lg text-ink-gray-7">
				{{ __("Everyone is here.") }}
			</p>
			<template v-else>
				<Button
					size="lg"
					variant="outline"
					class="mt-3 min-h-11"
					:label="isAllTicked ? __('Tick nobody') : __('Tick all {0}', [people.length])"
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
					<p v-if="problem" role="alert" class="mb-2 text-base text-ink-red-8">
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
import BottomAction from "@/components/BottomAction.vue";
import LoadState from "@/components/LoadState.vue";
import PickRow from "@/components/PickRow.vue";
import { __ } from "@/translate";

import { useCheckIn } from "./gate";
import StoppedList from "./StoppedList.vue";
import type { Stopped, Waiting } from "./types";

const props = defineProps<{ session: string; title: string }>();
const emit = defineEmits<{ back: [] }>();

const titleId = useId();
const waiting = useRead<Waiting[]>("campit.arrive.get_not_here_yet", { session: props.session });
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
