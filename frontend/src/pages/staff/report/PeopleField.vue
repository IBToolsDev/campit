<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who was in an incident or saw it: own campers from a list, everybody else by a typed name. -->
	<fieldset>
		<legend data-slot="label" class="mb-1.5">{{ __("Who was there?") }}</legend>
		<ul v-if="people.length" class="mb-3 space-y-3">
			<li
				v-for="(someone, number) in people"
				:key="number"
				class="rounded-5 border border-outline-gray-3 py-2 pe-2 ps-4"
			>
				<div class="flex min-h-11 items-center justify-between gap-2">
					<span class="min-w-0 break-words text-lg-medium text-ink-gray-9">
						{{ someone.name }}
					</span>
					<Button
						size="lg"
						variant="ghost"
						class="min-h-11 min-w-11 shrink-0"
						icon="lucide-x"
						:aria-label="__('Take {0} out', [someone.name])"
						@click="people = people.filter((one) => one !== someone)"
					/>
				</div>
				<div class="flex flex-wrap gap-x-6">
					<label
						v-for="role in ROLES"
						:key="role.value"
						class="flex min-h-11 cursor-pointer items-center gap-2 text-lg text-ink-gray-8"
					>
						<input
							v-model="someone.role"
							type="radio"
							class="size-5 border-outline-gray-5 bg-surface-base text-accent"
							:name="`${id}-${number}`"
							:value="role.value"
							:aria-label="`${someone.name}: ${role.label}`"
						/>
						{{ role.label }}
					</label>
				</div>
			</li>
		</ul>
		<Button
			size="lg"
			class="min-h-11"
			icon-left="lucide-plus"
			:label="__('Add Someone')"
			@click="open"
		/>
		<AppSheet v-model:open="isOpen" :title="__('Add Someone')">
			<div class="space-y-5">
				<ul
					v-if="left.length"
					class="divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
				>
					<li v-for="camper in left" :key="camper.registration">
						<button
							type="button"
							class="flex min-h-14 w-full items-center gap-3 px-4 py-2 text-start text-lg-medium text-ink-gray-9 hover:bg-surface-gray-2 active:bg-surface-gray-3"
							@click="add(getName(camper), camper.registration)"
						>
							<Avatar
								class="size-9 shrink-0 text-base-medium"
								:label="camper.first_name"
								:image="getPhoto(camper)"
								aria-hidden="true"
							/>
							<span class="min-w-0 break-words">{{ getName(camper) }}</span>
						</button>
					</li>
				</ul>
				<form class="space-y-3" novalidate @submit.prevent="addTyped">
					<TextInput
						v-model="typed"
						maxlength="140"
						autocomplete="off"
						:label="campers.length ? __('Someone else') : __('First and last name')"
						:error="problem"
					/>
					<Button type="submit" size="lg" class="min-h-12 w-full" :label="__('Add')" />
				</form>
			</div>
		</AppSheet>
	</fieldset>
</template>

<script lang="ts">
export interface Someone {
	name: string;
	/** Of a camper from the own cabin. Everybody else is a typed name. */
	registration?: string;
	role: "Involved" | "Witness";
}
</script>

<script setup lang="ts">
import { Avatar, Button, TextInput } from "frappe-ui";
import { computed, ref, useId } from "vue";

import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

import { getName, getPhoto, type Camper } from "../cabin/camper";

const props = defineProps<{ campers: Camper[] }>();
const people = defineModel<Someone[]>({ required: true });

const ROLES = [
	{ value: "Involved", label: __("Was in it") },
	{ value: "Witness", label: __("Saw it") },
];

const id = useId();
const isOpen = ref(false);
const typed = ref("");
const problem = ref("");
const left = computed(() =>
	props.campers.filter(
		({ registration }) => !people.value.some((one) => one.registration === registration)
	)
);

function open() {
	typed.value = problem.value = "";
	isOpen.value = true;
}

function add(name: string, registration?: string) {
	people.value = [...people.value, { name, registration, role: "Involved" }];
	isOpen.value = false;
}

function addTyped() {
	problem.value = typed.value.trim() ? "" : __("Enter the name.");
	if (!problem.value) add(typed.value.trim());
}
</script>
