<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who comes to camp now: search or scan, look at the card, and check them in. -->
	<GatePage
		ref="page"
		:title="__('Arrive')"
		:label="__('Name, phone or group')"
		:nobody="
			__(
				'Check the spelling, or try the name of a parent. The camper may be in another camp week.'
			)
		"
		:search="search"
	>
		<template #first>
			<NotHereYet
				v-if="open"
				:session="open.name"
				:title="open.title"
				:to-confirm="open.to_confirm"
				@back="
					open = null;
					search.found.reload();
				"
			/>
			<template v-else>
				<h2 class="mt-5 text-xl-semibold text-ink-gray-9">{{ __("Not here yet") }}</h2>
				<ul class="mt-2 space-y-2">
					<li v-for="week in search.found.data!.weeks" :key="week.name">
						<button
							type="button"
							class="flex min-h-14 w-full items-center gap-3 rounded-5 border border-outline-gray-3 px-4 py-3 text-start"
							:disabled="!!week.starts_on"
							@click="open = week"
						>
							<span class="min-w-0 flex-1">
								<span class="block text-lg-medium text-ink-gray-9">
									{{ week.title }}
								</span>
								<span class="block text-base text-ink-gray-7">
									{{
										week.starts_on
											? __("Starts on {0}", [formatDay(week.starts_on)])
											: __("Campers still to come: {0}", [week.to_come])
									}}
								</span>
							</span>
							<span
								v-if="!week.starts_on"
								class="lucide-chevron-right size-5 shrink-0 rtl:-scale-x-100"
								aria-hidden="true"
							/>
						</button>
					</li>
				</ul>
				<div class="mt-5 space-y-4 pb-10">
					<ArriveCard
						v-for="card in search.found.data!.cards"
						:key="card.key"
						:card="card"
						is-closed
						@changed="page!.refresh(false)"
					/>
				</div>
			</template>
		</template>
		<ArriveCard
			v-for="card in search.found.data!.cards"
			:key="card.key"
			:card="card"
			@changed="page!.refresh($event)"
		/>
	</GatePage>
</template>

<script setup lang="ts">
import { ref, useTemplateRef } from "vue";

import { formatDay } from "@/dates";

import ArriveCard from "./gate/ArriveCard.vue";
import { useSearch } from "./gate/gate";
import GatePage from "./gate/GatePage.vue";
import NotHereYet from "./gate/NotHereYet.vue";
import type { Arrivals } from "./gate/types";

const search = useSearch<Arrivals>("campit.arrive.find_arrivals");
const page = useTemplateRef<InstanceType<typeof GatePage>>("page");
/** The camp week whose list of campers is open. */
const open = ref<Arrivals["weeks"][number] | null>(null);
</script>
