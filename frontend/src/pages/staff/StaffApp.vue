<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The staff app: the tabs of one job at a time. The server checks the job again with each request. -->
	<MobileShell v-if="isMobile">
		<StaffHeader />
		<PullToRefresh />
		<main class="flex min-h-full flex-col">
			<StaffPage />
		</main>
		<template v-if="job" #nav>
			<MobileNav>
				<MobileNavItem
					v-for="tab in tabs"
					:key="tab.screen"
					:label="tab.label"
					:icon="tab.icon"
					:route="tab.route"
					:active="tab.screen === openTab"
				/>
			</MobileNav>
		</template>
	</MobileShell>
	<DesktopShell v-else>
		<template #sidebar>
			<Sidebar
				:collapsible="false"
				:aria-label="__('Pages')"
				class="border-e border-outline-gray-1"
			>
				<SidebarHeader
					:title="boot.camp.name"
					:subtitle="boot.user.full_name"
					:menu-items="staffMenu"
				>
					<template #prefix>
						<img :src="boot.camp.logo" alt="" />
					</template>
				</SidebarHeader>
				<p v-if="job" class="truncate px-4 pt-3 text-base text-ink-gray-7">
					{{ JOBS[job].label }}
				</p>
				<div class="space-y-0.5 px-2 pt-2">
					<SidebarItem
						v-for="tab in tabs"
						:key="tab.screen"
						:label="tab.label"
						:icon="tab.icon"
						:route="tab.route"
						:active="tab.screen === openTab"
						class="h-9"
					>
						<span class="truncate text-base">{{ tab.label }}</span>
					</SidebarItem>
				</div>
			</Sidebar>
		</template>
		<main class="flex min-h-dvh flex-col">
			<!-- Without a height, so that nothing moves when it comes and goes. -->
			<div class="sticky top-0 z-10 flex h-0 justify-end">
				<ConnectionStatus class="m-3" />
			</div>
			<StaffPage />
		</main>
	</DesktopShell>
</template>

<script setup lang="ts">
import {
	DesktopShell,
	MobileNav,
	MobileNavItem,
	MobileShell,
	Sidebar,
	SidebarHeader,
	SidebarItem,
} from "frappe-ui";
import { computed, onBeforeUnmount, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { boot } from "@/boot";
import PullToRefresh from "@/layouts/PullToRefresh.vue";
import { useIsMobile } from "@/layouts/useIsMobile";
import { staffMenu } from "@/navigation";

import ConnectionStatus from "./ConnectionStatus.vue";
import { chooseJob, getFirstScreen, job, JOBS, staff, tabs } from "./staff";
import StaffHeader from "./StaffHeader.vue";
import StaffPage from "./StaffPage.vue";

const isMobile = useIsMobile();
const route = useRoute();
const router = useRouter();

/** The tab of the open page. A page with none, such as a report of the nurse, was opened from Me. */
const openTab = computed(() => {
	const open = route.meta.tab ?? route.path.split("/")[2];
	return tabs.value.some((tab) => tab.screen === open) ? open : "me";
});

/** Keep the page and the job together: a link to a page of another job of the user changes the job. */
watch(
	[() => route.path, () => staff.data],
	() => {
		if (!route.meta.isStaffApp || !job.value) return;
		const { jobs } = route.meta;
		const other = jobs?.find((one) => staff.data!.jobs.includes(one));
		if (jobs?.includes(job.value)) return;
		if (other) chooseJob(other);
		else if (jobs || route.name === "staff") router.replace(getFirstScreen(job.value));
	},
	{ immediate: true }
);

/** How often an open app asks again, in ms: a camp week ends at midnight, and the office can take a job away. */
const EACH = 5 * 60_000;
const timer = window.setInterval(() => document.hidden || staff.reload(), EACH);
/** A phone comes back from a pocket. */
const comeBack = () => document.hidden || staff.reload();
document.addEventListener("visibilitychange", comeBack);
onBeforeUnmount(() => {
	window.clearInterval(timer);
	document.removeEventListener("visibilitychange", comeBack);
});
</script>
