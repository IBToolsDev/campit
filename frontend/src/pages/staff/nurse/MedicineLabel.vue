<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What a medicine is and how the camper takes it. -->
	<div class="min-w-0 break-words text-p-base text-ink-gray-7">
		<p class="text-lg-medium text-ink-gray-9">
			{{ [medicine.medication_name, medicine.dose].filter(Boolean).join(", ") }}
		</p>
		<p v-if="how">{{ how }}</p>
		<p v-if="medicine.instructions" class="whitespace-pre-line text-ink-gray-9">
			{{ medicine.instructions }}
		</p>
		<slot />
	</div>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { __ } from "@/translate";

import type { Label } from "./nurse";

const props = defineProps<{ medicine: Label }>();

const how = computed(() => {
	const { route, reason } = props.medicine;
	return [route && __(route), reason && __("For: {0}", [reason])].filter(Boolean).join(" · ");
});
</script>
