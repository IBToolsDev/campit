<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Whom the nurse can call about a camper, as links that a phone opens. -->
	<ul v-if="phones.length" :aria-label="__('Whom you can call')">
		<li v-for="one in phones" :key="one.phone">
			<a
				class="inline-flex min-h-11 max-w-full items-center gap-2 text-lg-medium text-ink-gray-9"
				:href="`tel:${one.phone}`"
			>
				<span class="lucide-phone size-4 shrink-0" aria-hidden="true" />
				<span class="min-w-0 break-words">
					{{ one.name }} <bdi class="underline underline-offset-4">{{ one.phone }}</bdi>
				</span>
			</a>
		</li>
	</ul>
	<p v-else class="text-p-base text-ink-gray-7">
		{{ __("Campit knows no phone number. Please ask the camp office.") }}
	</p>
</template>

<script setup lang="ts">
import { __ } from "@/translate";

import type { Phone } from "./nurse";

defineProps<{ phones: Phone[] }>();
</script>
