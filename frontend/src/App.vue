<template>
	<!-- reka-ui parts, such as the menu, read the direction from here and not from the page. -->
	<ConfigProvider :dir="direction">
		<FrappeUIProvider>
			<!-- Until the camp knows the user: one screen, with nowhere else to go but the user's own menu. -->
			<MobileShell v-if="boot.account.state !== 'ready'">
				<AppHeader />
				<main class="h-full">
					<AboutYou v-if="boot.account.state === 'about_you'" />
					<Invitation v-else-if="boot.account.state === 'invited'" />
					<OfficeLinks v-else />
				</main>
			</MobileShell>
			<!-- pages/staff/StaffApp.vue, with a shell of its own. -->
			<RouterView v-else-if="route.meta.isStaffApp" />
			<MobileShell v-else-if="isMobile">
				<AppHeader />
				<PullToRefresh />
				<PageView />
				<template #nav>
					<AppTabs />
				</template>
			</MobileShell>
			<DesktopShell v-else>
				<template #sidebar>
					<AppSidebar />
				</template>
				<PageView />
			</DesktopShell>
		</FrappeUIProvider>
	</ConfigProvider>
</template>

<script setup lang="ts">
import { DesktopShell, FrappeUIProvider, MobileShell } from "frappe-ui";
import { ConfigProvider } from "reka-ui";
import { useRoute } from "vue-router";

import { boot } from "./boot";
import AppHeader from "./layouts/AppHeader.vue";
import AppSidebar from "./layouts/AppSidebar.vue";
import AppTabs from "./layouts/AppTabs.vue";
import PageView from "./layouts/PageView.vue";
import PullToRefresh from "./layouts/PullToRefresh.vue";
import { useIsMobile } from "./layouts/useIsMobile";
import AboutYou from "./pages/AboutYou.vue";
import Invitation from "./pages/Invitation.vue";
import OfficeLinks from "./pages/OfficeLinks.vue";

const isMobile = useIsMobile();
const route = useRoute();
const direction = document.documentElement.dir as "ltr" | "rtl";
</script>
