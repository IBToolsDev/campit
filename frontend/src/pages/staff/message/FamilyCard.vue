<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A family that the camp may have to call: whose parents they are, and each phone as a link. -->
	<article
		class="rounded-5 border px-4 py-3"
		:class="family.reached_by === 'nobody' ? 'border-outline-red-4' : 'border-outline-gray-3'"
	>
		<h3 class="break-words text-lg-semibold text-ink-gray-9">
			{{
				family.campers
					.map(({ name, cabin }) => (cabin ? `${name} (${cabin})` : name))
					.join(", ")
			}}
		</h3>
		<ul>
			<li v-for="adult in adults" :key="adult.name" class="text-base text-ink-gray-7">
				<a
					v-if="adult.phone"
					class="inline-flex min-h-11 max-w-full items-center gap-2 text-lg-medium text-ink-gray-9"
					:href="`tel:${adult.phone}`"
				>
					<span class="lucide-phone size-4 shrink-0" aria-hidden="true" />
					<span class="min-w-0 break-words">
						{{ adult.name }}
						<bdi class="underline underline-offset-4">{{ adult.phone }}</bdi>
					</span>
				</a>
				<p v-else class="flex min-h-11 items-center text-lg-medium text-ink-gray-9">
					{{ __("{0}: no phone number", [adult.name]) }}
				</p>
				<p v-if="adult.reasons.length" class="-mt-1 pb-1">
					{{ adult.reasons.join(" · ") }}
				</p>
			</li>
		</ul>
		<p v-if="!adults.length" class="text-p-base text-ink-gray-7">
			{{ __("Campit knows no adult of this family. Please ask the camp office.") }}
		</p>
	</article>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { __ } from "@/translate";

import type { FamilyToCall } from "./message";

const props = defineProps<{ family: FamilyToCall }>();

/** Where only some of the adults missed it, the others need no call. */
const adults = computed(() =>
	props.family.reached_by === "not_everyone"
		? props.family.adults.filter((adult) => !adult.is_reached)
		: props.family.adults
);
</script>
