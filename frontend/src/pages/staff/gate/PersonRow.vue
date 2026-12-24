<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Someone on a card of the gate, with a photo that is large enough to know them by. -->
	<li class="py-3 text-base text-ink-gray-7">
		<div class="flex items-center gap-3">
			<Avatar
				class="size-14 shrink-0"
				size="3xl"
				:label="person.name"
				:image="person.photo || undefined"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<p class="break-words text-lg-semibold text-ink-gray-9">{{ person.name }}</p>
				<p v-if="place">{{ place }}</p>
			</div>
			<slot name="side" />
		</div>
		<!-- Under the name, with all the room there is. -->
		<div class="ps-[4.25rem]"><slot /></div>
	</li>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { computed } from "vue";

import { __ } from "@/translate";

import { staff } from "../staff";
import { hasNights, hasSeveralWeeks } from "./gate";
import type { Person } from "./types";

const props = defineProps<{ person: Person; needsCabin?: boolean }>();

const place = computed(() => {
	const { position, cabin, session, session_title } = props.person;
	const noCabin = props.needsCabin && !position && hasNights(session);
	const where = (cabin || noCabin) && `${staff.data!.cabin_label}: ${cabin || __("none yet")}`;
	return [position, where, hasSeveralWeeks.value && session_title].filter(Boolean).join(", ");
});
</script>
