<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Someone must not take this child. The gate cannot know who stands there, so it shows for every adult. -->
	<section
		class="mt-3 rounded-5 border-2 border-outline-red-4 bg-surface-red-2 px-4 py-3 text-ink-red-8"
		:aria-labelledby="titleId"
	>
		<h3 :id="titleId" class="flex items-center gap-2 text-xl-semibold">
			<span class="lucide-octagon-x size-6 shrink-0" aria-hidden="true" />
			{{ __("Stop. Look at this first.") }}
		</h3>
		<div v-for="person in people" :key="person.registration">
			<div
				v-for="(stop, index) in person.stops"
				:key="index"
				class="mt-3 flex items-start gap-3"
			>
				<Avatar
					v-if="stop.photo"
					class="size-24 shrink-0"
					size="3xl"
					shape="square"
					:image="stop.photo"
					:label="__('Who must not take {0}', [person.first_name])"
				/>
				<div class="min-w-0 text-p-lg">
					<p class="text-lg-semibold">
						{{ __("This person must not take {0}", [person.first_name]) }}
					</p>
					<p v-if="stop.description" class="break-words">{{ stop.description }}</p>
					<p v-else-if="!stop.photo">{{ __("Ask the director who it is.") }}</p>
				</div>
			</div>
		</div>
		<p class="mt-3 text-p-lg">
			{{
				__(
					"Does this fit the adult in front of you? Keep the child, and call the director."
				)
			}}
		</p>
		<p class="mt-1 text-p-lg font-semibold">{{ __("Don't show this to the adult.") }}</p>
	</section>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { useId } from "vue";

import type { Departure } from "./types";

defineProps<{ people: Departure[] }>();
const titleId = useId();
</script>
