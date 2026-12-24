<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- In place of the button to pay, while the card is charged and the camp has not counted it yet. -->
	<p role="status" class="rounded-5 bg-surface-gray-2 px-4 py-3 text-p-lg text-ink-gray-8">
		{{
			__(
				"We are waiting for your bank. This can take a few minutes, so please do not pay again."
			)
		}}
	</p>
</template>

<script setup lang="ts">
import { useLookAgain } from "@/checkout";

const emit = defineEmits<{ look: [] }>();
useLookAgain(
	() => true,
	() => emit("look")
);
</script>
