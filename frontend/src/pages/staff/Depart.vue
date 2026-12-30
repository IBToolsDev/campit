<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who leaves camp, and with whom: search, scan or type the pickup code, tap the adult, and release. -->
	<GatePage
		ref="page"
		:title="__('Depart')"
		:label="hasDayCamp ? __('Name, phone or pickup code') : __('Name, phone or group')"
		:nobody="
			__('Check the spelling, or try the name of a parent. A pickup code is only for today.')
		"
		:search="search"
	>
		<template #first>
			<LateList
				:title="__('Still here')"
				:about="__('Their day or their camp week is over.')"
				:stays="data.late"
				@open="open"
			/>
			<NotReleased :stays="data.not_released" @open="open" @changed="refresh(false)" />
			<h2 class="mt-5 text-xl-semibold text-ink-gray-9">{{ __("Here now") }}</h2>
			<ul class="mt-1 divide-y divide-outline-gray-2">
				<li
					v-for="week in data.weeks"
					:key="week.name"
					class="py-3 text-base text-ink-gray-7"
				>
					<span class="block text-lg-medium text-ink-gray-9">{{ week.title }}</span>
					{{ __("Campers here: {0}", [week.here]) }}
				</li>
			</ul>
			<div class="mt-3 space-y-4 pb-10">
				<DepartCard
					v-for="card in data.cards"
					:key="card.key"
					:card="card"
					is-closed
					@changed="refresh(false)"
				/>
			</div>
		</template>
		<DepartCard
			v-for="card in data.cards"
			:key="card.key"
			:card="card"
			@changed="refresh"
			@open="open"
		/>
	</GatePage>
</template>

<script setup lang="ts">
import { computed, useTemplateRef } from "vue";

import DepartCard from "./gate/DepartCard.vue";
import { hasNights, useSearch } from "./gate/gate";
import GatePage from "./gate/GatePage.vue";
import LateList from "./gate/LateList.vue";
import NotReleased from "./gate/NotReleased.vue";
import type { Departures } from "./gate/types";
import { weeks } from "./staff";

const search = useSearch<Departures>("campit.depart.find_departures");
const page = useTemplateRef<InstanceType<typeof GatePage>>("page");
const data = computed(() => search.found.data!);

/** Only the families of a day camp have a pickup code. */
const hasDayCamp = computed(() => weeks.value.some((week) => !hasNights(week.name)));

const refresh = (isDone: boolean) => page.value!.refresh(isDone);
const open = (name: string) => search.askFor({ search: name });
</script>
