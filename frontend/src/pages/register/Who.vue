<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody v-if="!everyone.length" :title="__('Who is going to camp?')">
		<EmptyState
			drawing="backpack"
			:title="__('Add your camper')"
			:body="
				register.can_add_child
					? __('Add each child who is going to camp. You only do this once.')
					: register.notice ||
					  __('Ask a parent or guardian of your household to register the children.')
			"
		>
			<Button
				v-if="register.can_add_child"
				variant="solid"
				size="lg"
				class="main-action min-h-11 px-5"
				:label="__('Add a child')"
				@click="isAdding = true"
			/>
		</EmptyState>
	</PageBody>
	<StepPage
		v-else
		:title="__('Who is going to camp?')"
		:step="step"
		:steps="steps"
		:action="__('Continue')"
		:problem="problem"
		@next="goOn"
	>
		<p v-if="register.notice" class="text-p-lg text-ink-gray-7">{{ register.notice }}</p>
		<p v-else-if="wanted" class="text-p-lg text-ink-gray-7">
			<span class="text-lg-medium text-ink-gray-9">{{ wanted.title }}</span
			><br />{{ formatDays(wanted.start_date, wanted.end_date) }}
		</p>
		<GroupCode v-if="register.group" :register="register" :reload="reload" />
		<div class="space-y-3">
			<PickRow
				v-for="one in everyone"
				:key="one.name"
				:label="
					one.name === register.person ? __('{0} (you)', [one.full_name]) : one.full_name
				"
				:disabled="!!getNote(one.name)"
				:model-value="cart.people.includes(one.name)"
				@update:model-value="pick(one.name, $event)"
			>
				<template #prefix>
					<Avatar
						size="2xl"
						class="shrink-0"
						:label="one.full_name"
						:image="one.photo || undefined"
					/>
				</template>
				{{ [getAbout(one), getNote(one.name)].filter(Boolean).join(". ") }}
			</PickRow>
		</div>
		<Button
			v-if="register.can_add_child"
			size="lg"
			class="min-h-11"
			icon-left="lucide-plus"
			:label="__('Add a child')"
			@click="isAdding = true"
		/>
		<GroupCode v-if="!register.group" :register="register" :reload="reload" />
	</StepPage>
	<PersonSheet
		v-model:open="isAdding"
		:grades="register.grades"
		:last-name="register.last_name"
		:is-adult="false"
		@saved="pickNew"
	/>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { computed, nextTick, ref } from "vue";
import { useRouter } from "vue-router";

import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";
import PickRow from "@/components/PickRow.vue";
import { STATUSES } from "@/components/StatusText.vue";
import StepPage from "@/components/StepPage.vue";
import { formatDays } from "@/dates";
import { __ } from "@/translate";

import PersonSheet from "../family/PersonSheet.vue";
import { cart, setPerson } from "./cart";
import GroupCode from "./GroupCode.vue";
import { canJoin, getAbout, type Step } from "./types";

const props = defineProps<Step>();
const router = useRouter();
const isAdding = ref(false);
const problem = ref("");

const everyone = computed(() => [...props.register.children, ...props.register.people]);
const wanted = computed(() =>
	props.register.sessions.find((session) => session.name === cart.wanted)
);

/** Why this person cannot be picked, or nothing. */
function getNote(person: string): string {
	const choices = Object.values(props.register.choices[person] || {});
	if (choices.some(canJoin)) return "";
	const registered = choices.filter((choice) => choice.state === "Registered");
	if (!registered.length) return __("No open camp week fits");
	// Someone who only waits has no place yet.
	const waiting =
		registered.every((choice) => choice.status !== "Confirmed") && registered[0].status;
	return waiting ? STATUSES[waiting].label : __("Signed up already");
}

function pick(person: string, isGoing: boolean) {
	problem.value = "";
	setPerson(props.register, person, isGoing);
}

async function pickNew(person: string) {
	await props.reload();
	await nextTick();
	if (!getNote(person)) pick(person, true);
}

function goOn() {
	if (cart.people.length) router.push(props.next);
	else problem.value = __("Tick who is going to camp.");
}
</script>
