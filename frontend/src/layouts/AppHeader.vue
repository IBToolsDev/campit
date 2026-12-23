<template>
	<!-- The top of a phone page: whose camp this is, and the user's own menu. -->
	<PageHeader class="px-5">
		<div class="flex min-w-0 items-center gap-2.5">
			<img :src="boot.camp.logo" alt="" class="size-7 shrink-0" />
			<span class="truncate text-lg-semibold text-ink-gray-9">{{ boot.camp.name }}</span>
		</div>
		<Dropdown :options="[{ group: boot.user.full_name, options: userMenu }]" align="end">
			<button
				type="button"
				class="your-menu -me-1.5 grid size-11 shrink-0 place-items-center rounded-full [&_.text-ink-gray-5]:text-ink-gray-7"
				:aria-label="__('Your menu')"
			>
				<Avatar
					:label="boot.user.full_name"
					:image="boot.user.image || undefined"
					size="lg"
				/>
			</button>
			<template #group-label="{ group }">
				<span class="truncate" dir="auto">{{ group.group }}</span>
			</template>
		</Dropdown>
	</PageHeader>
</template>

<script setup lang="ts">
import { Avatar, Dropdown, PageHeader } from "frappe-ui";

import { boot } from "@/boot";
import { userMenu } from "@/navigation";
</script>
