<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The group with which the family comes, or the way to type its code. -->
	<div
		v-if="register.group"
		class="rounded-5 bg-surface-gray-2 px-4 py-2 text-base text-ink-gray-7 sm:flex sm:items-center sm:justify-between sm:gap-3"
	>
		<p class="min-w-0 break-words">
			<span class="block text-base-medium text-ink-gray-9">
				{{ __("With {0}", [register.group.organization]) }}
			</span>
			{{ __("The group leader sees who comes, and which forms are missing.") }}
			<span v-if="register.group.travels_together" class="mt-1 block">
				{{
					__(
						"The group comes and goes together. When camp ends, its leader takes each camper home."
					)
				}}
			</span>
		</p>
		<Button
			size="lg"
			variant="ghost"
			class="-ms-3 min-h-11 shrink-0 sm:ms-0"
			:label="__('Leave the group')"
			@click="use(null)"
		/>
	</div>
	<div v-else>
		<Button
			size="lg"
			variant="ghost"
			class="-ms-3 min-h-11 max-w-full"
			icon-left="lucide-users-round"
			:label="__('I have a group code')"
			@click="isOpen = true"
		/>
	</div>
	<AppSheet v-model:open="isOpen" :title="__('Your group')">
		<form class="space-y-5" novalidate @submit.prevent="use(code)">
			<TextInput
				v-model="code"
				maxlength="20"
				autocomplete="off"
				autocapitalize="characters"
				spellcheck="false"
				required
				:label="__('Group code')"
				:description="
					__('Eight letters and numbers, from the leader of your church or group.')
				"
				:error="problem"
			/>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isChecking"
				:label="__('Use this code')"
			/>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Go back')"
				@click="isOpen = false"
			/>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, TextInput } from "frappe-ui";
import { nextTick, ref, watch } from "vue";

import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

import { cart } from "./cart";
import type { Step } from "./types";

const props = defineProps<Pick<Step, "register" | "reload">>();
const isOpen = ref(false);
const code = ref("");
const problem = ref("");
const isChecking = ref(false);
watch(isOpen, () => (code.value = problem.value = ""));

/** Read Register again as a family of the group with *typed*, or of none. */
async function use(typed: string | null) {
	problem.value = typed?.trim() === "" ? __("Enter the code of your group.") : "";
	if (problem.value) return;
	cart.join_code = typed;
	isChecking.value = true;
	await props.reload();
	await nextTick();
	isChecking.value = false;
	if (typed && !props.register.group) problem.value = props.register.notice!;
	else isOpen.value = false;
}
</script>
