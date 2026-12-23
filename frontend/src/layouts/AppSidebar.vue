<template>
	<Sidebar :collapsible="false" :aria-label="__('Pages')" class="border-e border-outline-gray-1">
		<SidebarHeader
			:title="boot.camp.name"
			:subtitle="boot.user.full_name"
			:menu-items="userMenu"
		>
			<template #prefix>
				<img :src="boot.camp.logo" alt="" />
			</template>
		</SidebarHeader>
		<div class="space-y-0.5 px-2 pt-2">
			<SidebarItem v-for="page in pages" :key="page.route" v-bind="page" class="h-9">
				<span class="truncate text-base">{{ page.label }}</span>
			</SidebarItem>
		</div>
	</Sidebar>
</template>

<script setup lang="ts">
import { Sidebar, SidebarHeader, SidebarItem } from "frappe-ui";

import { boot } from "@/boot";
import { pages, userMenu } from "@/navigation";
</script>
