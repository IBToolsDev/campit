<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the camp wrote about a form that it sent back. -->
	<div class="rounded-5 border border-outline-gray-5 px-4 py-3 text-p-lg text-ink-gray-8">
		<p class="flex items-center gap-2 text-lg-semibold text-ink-gray-9">
			<span class="lucide-pencil-line size-5 shrink-0" aria-hidden="true" />
			{{ __("The camp asks you to correct this") }}
		</p>
		<p class="mt-1 whitespace-pre-line break-words">{{ note }}</p>
	</div>
</template>

<script setup lang="ts">
defineProps<{ note: string }>();
</script>
