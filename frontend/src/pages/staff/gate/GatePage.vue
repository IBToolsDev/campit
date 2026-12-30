<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A tab of the gate: the search, always in reach, and under it the cards or the first page of the tab. -->
	<PageBody class="!pb-0" :title="title">
		<form
			role="search"
			class="sticky top-0 z-10 -mx-5 mt-3 flex items-end gap-2 bg-surface-base px-5 py-2 md:-mx-10 md:px-10"
			@submit.prevent="search.askTyped()"
		>
			<TextInput
				ref="field"
				class="min-w-0 flex-1"
				size="lg"
				variant="outline"
				enterkeyhint="search"
				autocapitalize="words"
				spellcheck="false"
				maxlength="80"
				:label="label"
				:model-value="search.typed.value"
				@update:model-value="search.type($event as string)"
			>
				<template v-if="search.typed.value || !search.isFirst.value" #suffix>
					<button
						type="button"
						class="-me-3 flex size-12 items-center justify-center"
						:aria-label="__('Clear the search')"
						@click="startAgain"
					>
						<span class="lucide-x size-5" aria-hidden="true" />
					</button>
				</template>
			</TextInput>
			<Button
				size="lg"
				variant="outline"
				class="min-h-12 shrink-0"
				icon-left="lucide-scan-qr-code"
				:label="__('Scan')"
				@click="isScanning = true"
			/>
		</form>
		<ScanSheet v-model:open="isScanning" @found="search.askFor({ pass_key: $event })" />

		<LoadState v-if="!found.error || isFirstKept" :resource="found">
			<slot v-if="search.isFirst.value" name="first" />
			<div v-else class="pb-10" :aria-busy="found.loading">
				<p class="sr-only" role="status">{{ __("Found: {0}", [count]) }}</p>
				<p v-if="search.isTooShort.value" class="mt-6 text-p-lg text-ink-gray-7">
					{{ __("Type at least 2 letters of a name, or 4 digits of a phone number.") }}
				</p>
				<EmptyState
					v-else-if="!count"
					drawing="search"
					:title="__('Nobody found')"
					:body="nobody"
				/>
				<div v-else class="mt-3 space-y-4"><slot /></div>
				<p v-if="found.data!.has_more" class="mt-4 text-p-lg text-ink-gray-7">
					{{ __("There are more. Type more of the name.") }}
				</p>
			</div>
		</LoadState>
		<div v-else class="mt-6 space-y-3" role="alert">
			<p class="text-p-lg text-ink-red-8">{{ getErrorText(found.error) }}</p>
			<Button size="lg" class="min-h-11" :label="__('Try again')" @click="found.reload()" />
		</div>
	</PageBody>
</template>

<script setup lang="ts">
import { Button, TextInput } from "frappe-ui";
import { computed, onMounted, ref, useTemplateRef } from "vue";

import { getErrorText } from "@/api";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";

import { useFresh } from "../useFresh";
import type { Search } from "./gate";
import ScanSheet from "./ScanSheet.vue";

const props = defineProps<{
	title: string;
	label: string;
	/** What somebody can try when nobody was found. */
	nobody: string;
	search: Search<{ cards: unknown[]; has_more: boolean; weeks: unknown[] }>;
}>();

const isScanning = ref(false);
const field = useTemplateRef<InstanceType<typeof TextInput>>("field");
const found = props.search.found;
const count = computed(() => found.data?.cards.length ?? 0);

/** The first page stays when a later read of it gets no answer. An answer to a search has no camp weeks. */
const isFirstKept = computed(() => props.search.isFirst.value && !!found.data?.weeks.length);
useFresh(() => props.search.isFirst.value && found.reload());

/** The cursor in the field, and the card where it is, so that the staff member sees what the tap did. */
const focus = () => field.value?.focus({ preventScroll: true });
onMounted(focus);

function startAgain() {
	props.search.askFor({});
	focus();
}

/** After a tap: the cards as they are now. When nobody of the family is left to do, the next search can start. */
async function refresh(isDone: boolean) {
	if (isDone) {
		props.search.clear();
		focus();
	}
	await found.reload();
}
defineExpose({ refresh });
</script>
