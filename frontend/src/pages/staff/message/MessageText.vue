<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What a message says, as somebody typed it. -->
	<div class="rounded-5 bg-surface-gray-2 px-4 py-3">
		<p v-if="subject" class="break-words text-lg-semibold text-ink-gray-9">{{ subject }}</p>
		<p class="whitespace-pre-line break-words text-p-base text-ink-gray-8">
			{{ message.trim() }}
		</p>
	</div>
</template>

<script setup lang="ts">
defineProps<{ subject: string | null; message: string }>();
</script>
