<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Whether someone still takes a medicine of last season. -->
	<div class="px-4 pb-4">
		<div
			class="grid grid-cols-2 gap-3"
			role="group"
			:aria-label="medicine.medication_name"
			:aria-describedby="error ? `${id}-error` : undefined"
		>
			<Button
				size="lg"
				variant="outline"
				class="min-h-12"
				:class="{ '!border-accent': isTaken, 'col-span-2': !medicine.can_edit }"
				:icon-left="isTaken ? 'lucide-check' : undefined"
				:label="__('Still takes it')"
				:aria-pressed="isTaken"
				:aria-invalid="error ? 'true' : undefined"
				@click="emit('keep')"
			/>
			<!-- The camp has it now, so only the camp can take it off the list. -->
			<Button
				v-if="medicine.can_edit"
				size="lg"
				variant="outline"
				class="min-h-12"
				:label="__('No longer')"
				:loading="isRemoving"
				@click="drop"
			/>
		</div>
		<p v-if="error" :id="`${id}-error`" role="alert" class="mt-2 text-base text-ink-red-7">
			{{ error }}
		</p>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref, useId } from "vue";

import type { Medicine } from "./types";

const props = defineProps<{
	medicine: Medicine;
	isTaken: boolean;
	error?: string;
	/** Take it off the list. */
	remove: () => Promise<unknown>;
}>();
const emit = defineEmits<{ keep: [] }>();

const id = useId();
const isRemoving = ref(false);

async function drop() {
	isRemoving.value = true;
	await props.remove();
	isRemoving.value = false;
}
</script>
