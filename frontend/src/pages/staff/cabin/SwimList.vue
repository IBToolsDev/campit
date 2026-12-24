<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The campers of one camp week with their swim levels. A row stays where it is after a test, so that the next
	     one does not move under a thumb. -->
	<LoadState :resource="list">
		<section class="mt-6" :aria-label="week.title">
			<h2 class="flex justify-between gap-3 text-lg-semibold text-ink-gray-9">
				{{ week.title }}
				<span class="shrink-0 text-base text-ink-gray-7">
					{{ __("Not tested: {0}", [untested]) }}
				</span>
			</h2>
			<p v-if="!found.length" class="mt-3 text-p-lg text-ink-gray-7">
				{{ search ? __("No camper has this name.") : __("Nobody is registered yet.") }}
			</p>
			<ul
				v-else
				class="mt-3 divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
			>
				<li v-for="camper in found" :key="camper.registration">
					<button
						type="button"
						class="flex min-h-16 w-full items-center gap-3 px-4 py-2 text-start hover:bg-surface-gray-2 active:bg-surface-gray-3"
						@click="open(camper)"
					>
						<Avatar
							class="size-11 shrink-0 text-lg-medium"
							:label="camper.first_name"
							:image="getPhoto(camper)"
							aria-hidden="true"
						/>
						<span class="min-w-0 flex-1 break-words text-lg-medium text-ink-gray-9">
							{{ getName(camper) }}
						</span>
						<span
							class="shrink-0 text-base"
							:class="getLevel(camper) ? 'text-ink-gray-9' : 'text-ink-gray-7'"
						>
							{{ __(getLevel(camper) || "Not Tested") }}
						</span>
					</button>
				</li>
			</ul>
		</section>
		<AppSheet v-if="chosen" v-model:open="isOpen" :title="getName(chosen)">
			<Avatar
				v-if="chosen.has_photo"
				class="mx-auto mb-4 !block size-28"
				:label="chosen.first_name"
				:image="getPhoto(chosen)"
				aria-hidden="true"
			/>
			<SwimLevelField
				:key="chosen.registration"
				:registration="chosen.registration"
				:level="getLevel(chosen)"
				:save="save"
			/>
		</AppSheet>
	</LoadState>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { computed, reactive, ref, shallowRef } from "vue";

import { useRead } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import LoadState from "@/components/LoadState.vue";
import { __ } from "@/translate";

import type { Week } from "../staff";
import { getName, getPhoto, saveSwimLevel, type Face } from "./camper";
import SwimLevelField from "./SwimLevelField.vue";

const props = defineProps<{ week: Week; search: string }>();

type Swimmer = Face & { swim_level: string | null };
const list = useRead<Swimmer[]>("campit.cabin_life.get_swim_list", { session: props.week.name });

/** What was saved here since the list came, by registration. */
const saved = reactive<Record<string, string>>({});
const getLevel = (camper: Swimmer): string =>
	saved[camper.registration] ?? camper.swim_level ?? "";
const untested = computed(() => list.data?.filter((camper) => !getLevel(camper)).length ?? 0);

/** Without accents, because a lifeguard types with wet hands. */
const simplify = (text: string): string =>
	text
		.normalize("NFD")
		.replace(/\p{Diacritic}/gu, "")
		.toLowerCase();
const found = computed(() => {
	const words = simplify(props.search).split(/\s+/).filter(Boolean);
	return (list.data ?? []).filter((camper) => {
		const name = simplify(getName(camper));
		return words.every((word) => name.includes(word));
	});
});

const chosen = shallowRef<Swimmer>();
const isOpen = ref(false);
function open(camper: Swimmer) {
	chosen.value = camper;
	isOpen.value = true;
}

async function save(registration: string, level: string) {
	await saveSwimLevel(registration, level);
	saved[registration] = level;
	if (chosen.value?.registration === registration) isOpen.value = false;
}
</script>
