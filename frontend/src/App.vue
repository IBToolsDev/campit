<template>
	<!-- reka-ui parts, such as the menu, read the direction from here and not from the page. -->
	<ConfigProvider :dir="direction">
		<FrappeUIProvider>
			<MobileShell v-if="isMobile">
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

import AppHeader from "./layouts/AppHeader.vue";
import AppSidebar from "./layouts/AppSidebar.vue";
import AppTabs from "./layouts/AppTabs.vue";
import PageView from "./layouts/PageView.vue";
import PullToRefresh from "./layouts/PullToRefresh.vue";
import { useIsMobile } from "./layouts/useIsMobile";

const isMobile = useIsMobile();
const direction = document.documentElement.dir as "ltr" | "rtl";
</script>
