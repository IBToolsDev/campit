<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Questions with their answers in plain words. -->
	<dl class="divide-y divide-outline-gray-2 border-y border-outline-gray-2">
		<div v-for="row in rows" :key="row.name" class="py-3">
			<dt class="text-base text-ink-gray-6">{{ row.label }}</dt>
			<dd class="mt-0.5 whitespace-pre-line break-words text-lg text-ink-gray-9">
				{{ row.text }}
				<span v-if="row.isFromLastTime" class="block text-base text-ink-gray-6">{{
					__("From last time")
				}}</span>
			</dd>
		</div>
	</dl>
</template>

<script setup lang="ts">
import type { AnswerRow } from "./lastTime";

defineProps<{ rows: AnswerRow[] }>();
</script>
