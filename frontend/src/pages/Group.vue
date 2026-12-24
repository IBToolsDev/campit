<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The church group of a leader: its link, who comes, and the places. With several groups, first a list. -->
	<LoadState :resource="groups">
		<EmptyState
			v-if="!groups.data!.length"
			is-page
			drawing="tent"
			:title="__('You do not lead a group now')"
			:body="
				__(
					'The camp says who leads a group. If you should see your group here, please call the camp.'
				)
			"
		/>
		<GroupDetails
			v-else-if="group"
			:key="group.name"
			:group="group"
			:is-only-one="groups.data!.length === 1"
			@changed="groups.reload()"
		/>
		<PageBody v-else :title="__('Your groups')">
			<ul class="mt-6 space-y-3">
				<li v-for="one in groups.data!" :key="one.name">
					<RouterLink
						:to="`/group/${one.name}`"
						class="flex items-center gap-3 rounded-5 border border-outline-gray-3 px-4 py-4 text-base text-ink-gray-7 hover:bg-surface-gray-2"
					>
						<span class="min-w-0 flex-1">
							<span class="block break-words text-lg-semibold text-ink-gray-9">
								{{ one.organization }}
							</span>
							<span class="block">{{ one.session_title }}</span>
							<span class="block">{{
								formatDays(one.start_date, one.end_date)
							}}</span>
						</span>
						<span
							class="lucide-chevron-right size-5 shrink-0 rtl:rotate-180"
							aria-hidden="true"
						/>
					</RouterLink>
				</li>
			</ul>
		</PageBody>
	</LoadState>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import { useRead } from "@/api";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { formatDays } from "@/dates";

import GroupDetails from "./group/GroupDetails.vue";
import type { Group } from "./group/types";

const route = useRoute();
const groups = useRead<Group[]>("campit.groups.get_groups");
const group = computed(() =>
	groups.data!.length === 1
		? groups.data![0]
		: groups.data!.find((one) => one.name === route.params.group)
);
</script>
