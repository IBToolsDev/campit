<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The top of a phone page: the camp weeks and the job, and whether the phone still reaches the camp. -->
	<PageHeader class="px-5">
		<div class="flex min-w-0 items-center gap-2.5">
			<img :src="boot.camp.logo" alt="" class="size-7 shrink-0" />
			<div class="min-w-0">
				<p class="truncate text-base-semibold text-ink-gray-9">
					{{ weeks.map((week) => week.title).join(", ") || boot.camp.name }}
				</p>
				<p v-if="job" class="truncate text-sm text-ink-gray-7">{{ JOBS[job].label }}</p>
			</div>
		</div>
		<div class="flex shrink-0 items-center">
			<ConnectionStatus />
			<!-- Me has the same for whoever has a job. -->
			<UserMenu v-if="!job" :options="staffMenu" />
		</div>
	</PageHeader>
</template>

<script setup lang="ts">
import { PageHeader } from "frappe-ui";

import { boot } from "@/boot";
import UserMenu from "@/layouts/UserMenu.vue";
import { staffMenu } from "@/navigation";

import ConnectionStatus from "./ConnectionStatus.vue";
import { job, JOBS, weeks } from "./staff";
</script>
