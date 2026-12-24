<template>
	<!-- The page of the current address, at least as high as the screen. -->
	<main class="flex min-h-full flex-col md:min-h-dvh">
		<SharedTab v-if="isMobile && sharesTab" />
		<RouterView v-slot="{ Component }">
			<LoadState :resource="{ data: !isWaiting }">
				<component :is="Component" />
			</LoadState>
		</RouterView>
	</main>
</template>

<script setup lang="ts">
import LoadState from "@/components/LoadState.vue";
import { sharesTab } from "@/navigation";
import { isWaiting } from "@/router";

import SharedTab from "./SharedTab.vue";
import { useIsMobile } from "./useIsMobile";

const isMobile = useIsMobile();
</script>
