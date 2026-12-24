<template>
	<MobileNav>
		<!-- Without "active", Vue passes false, and frappe-ui then marks no tab as the current one. A tap on that
		     one only scrolls up in frappe-ui. Here it also stops a page that is on its way. -->
		<MobileNavItem
			v-for="page in tabs"
			:key="page.route"
			v-bind="page"
			:active="isOpen(page.route)"
			@click="isOpen(page.route) && router.push(route.fullPath)"
		/>
	</MobileNav>
</template>

<script setup lang="ts">
import { MobileNav, MobileNavItem } from "frappe-ui";
import { useRoute, useRouter } from "vue-router";

import { extras, sharesTab, tabs } from "@/navigation";

const route = useRoute();
const router = useRouter();
const isAt = (path: string) => router.resolve(path).name === route.name;
const isOpen = (path: string) =>
	sharesTab && path === extras[0].route ? extras.some((page) => isAt(page.route)) : isAt(path);
</script>
