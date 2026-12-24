<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The phone of the camp, as large as the main button of a page. -->
	<a
		class="main-action flex min-h-12 w-full items-center justify-center gap-2 rounded-5 px-4 text-lg-medium"
		:href="`tel:${phone}`"
	>
		<span class="lucide-phone size-5 shrink-0" aria-hidden="true" />
		<bdi>{{ phone }}</bdi>
	</a>
</template>

<script setup lang="ts">
defineProps<{ phone: string }>();
</script>
