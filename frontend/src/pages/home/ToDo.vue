<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the camp still needs for someone, as links to where the family does it. -->
	<ul v-if="jobs.length">
		<li v-for="job in jobs" :key="job.label">
			<RouterLink
				:to="job.route"
				class="inline-flex min-h-11 items-center gap-2 text-lg-medium text-ink-gray-9 underline underline-offset-4"
				:aria-label="__('{0} for {1}', [job.label, name])"
			>
				<span
					class="size-5 shrink-0 text-ink-amber-8"
					:class="job.route === '/account' ? 'lucide-wallet' : 'lucide-clipboard-list'"
					aria-hidden="true"
				/>
				{{ job.label }}
			</RouterLink>
		</li>
	</ul>
</template>

<script setup lang="ts">
import type { Card } from "./types";

defineProps<{ jobs: Card["to_do"]; name: string }>();
</script>
