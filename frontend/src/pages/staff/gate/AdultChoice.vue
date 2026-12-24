<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The adults on the pickup lists of the children, to compare with the one who stands there. -->
	<fieldset class="mt-4">
		<legend class="text-lg-semibold text-ink-gray-9">
			{{ __("Who takes them home?") }}
		</legend>
		<p v-if="!adults.length" class="mt-1 text-p-lg text-ink-gray-7">
			{{ __("Nobody is on the pickup list. Call the director.") }}
		</p>
		<div class="mt-2 space-y-2">
			<label
				v-for="adult in adults"
				:key="adult.key"
				class="pick flex min-h-14 cursor-pointer items-center gap-3 rounded-5 border border-outline-gray-3 px-3 py-3 text-base text-ink-gray-7"
			>
				<Avatar
					class="size-16 shrink-0"
					size="3xl"
					:label="adult.name"
					:image="adult.photo || undefined"
					aria-hidden="true"
				/>
				<span class="min-w-0 flex-1">
					<span class="block break-words text-lg-medium text-ink-gray-9">
						{{ adult.name }}
					</span>
					<span v-if="adult.relationship" class="block">{{ adult.relationship }}</span>
					<span v-if="adult.notes" class="block break-words">{{ adult.notes }}</span>
					<span v-if="getOnly(adult)" class="block text-ink-red-8">
						{{ __("Only for {0}", [getOnly(adult)]) }}
					</span>
				</span>
				<input
					v-model="chosen"
					type="radio"
					class="size-6 shrink-0 border-outline-gray-5 bg-surface-base text-accent"
					:name="groupId"
					:value="adult.key"
				/>
			</label>
		</div>
	</fieldset>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { useId } from "vue";

import { joinNames } from "./gate";
import type { Adult, Departure } from "./types";

const props = defineProps<{ adults: Adult[]; children: Departure[] }>();
const chosen = defineModel<string>({ required: true });
const groupId = useId();

/** The children whom *adult* may take, when these are not all of them. */
function getOnly(adult: Adult): string {
	const may = props.children.filter((child) => child.adults.includes(adult.key));
	return may.length === props.children.length
		? ""
		: joinNames(may.map((child) => child.first_name));
}
</script>
