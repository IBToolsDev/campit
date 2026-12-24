<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The mark of frappe-ui's own inputs, for the labels that Campit draws itself. -->
	<template v-if="required">
		<span class="select-none text-ink-red-5" aria-hidden="true"> *</span>
		<span class="sr-only"> {{ __("(required)") }}</span>
	</template>
</template>

<script setup lang="ts">
defineProps<{ required: boolean }>();
</script>
