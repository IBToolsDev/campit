<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The two kinds of message, and the way back to an urgent one of the last hours. -->
	<div class="mt-5 space-y-3">
		<RouterLink
			v-for="way in WAYS"
			:key="way.to"
			class="flex min-h-20 items-center gap-4 rounded-5 border px-4 py-4"
			:class="way.isRed ? 'border-2 border-outline-red-4' : 'border-outline-gray-3'"
			:to="way.to"
		>
			<span
				class="size-6 shrink-0"
				:class="[way.icon, way.isRed ? 'text-ink-red-8' : 'text-accent']"
				aria-hidden="true"
			/>
			<span class="min-w-0 flex-1 text-p-base text-ink-gray-7">
				<span class="block text-lg-semibold text-ink-gray-9">{{ way.title }}</span>
				{{ way.about }}
			</span>
			<span
				class="lucide-chevron-right size-5 shrink-0 text-ink-gray-7 rtl:-scale-x-100"
				aria-hidden="true"
			/>
		</RouterLink>
		<section v-if="list.data?.length" class="pt-4" :aria-labelledby="titleId">
			<h2 :id="titleId" class="text-xl-semibold text-ink-gray-9">
				{{ __("Urgent messages since yesterday") }}
			</h2>
			<ul class="mt-1 divide-y divide-outline-gray-2">
				<li v-for="one in list.data" :key="one.message">
					<RouterLink
						class="flex min-h-14 items-center gap-3 py-2 text-base text-ink-gray-7"
						:to="getResultRoute(one.message)"
					>
						<span class="min-w-0 flex-1">
							<span class="block break-words text-lg-medium text-ink-gray-9">
								{{ one.subject || __("Urgent text message") }}
							</span>
							{{ one.sent_by }} · {{ formatMoment(one.sent_at) }}
						</span>
						<span
							class="lucide-chevron-right size-5 shrink-0 rtl:-scale-x-100"
							aria-hidden="true"
						/>
					</RouterLink>
				</li>
			</ul>
		</section>
	</div>
</template>

<script setup lang="ts">
import { useId } from "vue";
import { RouterLink } from "vue-router";

import { useRead } from "@/api";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import { getResultRoute, WAYS, type SentMessage } from "./message";

const titleId = useId();
const list = useRead<SentMessage[]>("campit.urgent.get_sent");
</script>
