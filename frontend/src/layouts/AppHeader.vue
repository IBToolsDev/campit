<template>
	<!-- The top of a phone page: whose camp this is, and the user's own menu. -->
	<PageHeader class="px-5">
		<div class="flex min-w-0 items-center gap-2.5">
			<img :src="boot.camp.logo" alt="" class="size-7 shrink-0" />
			<span class="truncate text-lg-semibold text-ink-gray-9">{{ boot.camp.name }}</span>
		</div>
		<UserMenu :options="userMenu" />
	</PageHeader>
</template>

<script setup lang="ts">
import { PageHeader } from "frappe-ui";

import { boot } from "@/boot";
import { userMenu } from "@/navigation";

import UserMenu from "./UserMenu.vue";
</script>
