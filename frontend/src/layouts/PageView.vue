<template>
	<!-- The page of the current address, at least as high as the screen. -->
	<main class="flex min-h-full flex-col md:min-h-dvh">
		<RouterView v-slot="{ Component }">
			<LoadState :resource="{ data: !isWaiting }">
				<component :is="Component" />
			</LoadState>
		</RouterView>
	</main>
</template>

<script setup lang="ts">
import LoadState from "@/components/LoadState.vue";
import { isWaiting } from "@/router";
</script>
