<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Find a camper by name. Without a name it shows those who have something to show, or everyone of a small
	     camp. -->
	<div>
		<TextInput
			v-model="search"
			type="search"
			autocomplete="off"
			:label="__('Find a camper')"
			:description="
				shown.length < campers.length && !search ? __('Type a name.') : undefined
			"
		/>
		<ul
			v-if="shown.length"
			class="mt-4 divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
		>
			<li v-for="camper in shown" :key="camper.person">
				<button
					type="button"
					class="flex min-h-14 w-full items-center gap-3 px-4 py-3 text-start hover:bg-surface-gray-2 active:bg-surface-gray-3"
					@click="emit('pick', camper.person)"
				>
					<span class="min-w-0 flex-1 break-words">
						<span class="block text-lg-medium text-ink-gray-9">{{ camper.name }}</span>
						<span v-if="camper.cabin" class="block text-p-base text-ink-gray-7">
							{{ camper.cabin }}
						</span>
						<span
							v-for="line in camper.lines"
							:key="line"
							class="block text-p-base text-ink-gray-8"
						>
							{{ line }}
						</span>
					</span>
					<span
						class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</button>
			</li>
		</ul>
		<p v-else-if="search" class="mt-4 text-p-lg text-ink-gray-7">
			{{ __("Nobody of this name is at camp now.") }}
		</p>
	</div>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { computed, ref } from "vue";

import { __ } from "@/translate";

import { fits } from "../names";

const props = defineProps<{
	campers: { person: string; name: string; cabin: string | null; lines?: string[] }[];
}>();
const emit = defineEmits<{ pick: [person: string] }>();

/** So many names fit on a phone without a search. */
const FEW = 12;
const search = ref("");
const shown = computed(() => {
	const { campers } = props;
	if (search.value.trim()) return campers.filter(({ name }) => fits(name, search.value));
	return campers.length > FEW ? campers.filter(({ lines }) => lines?.length) : campers;
});
</script>
