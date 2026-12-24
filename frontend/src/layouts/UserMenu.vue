<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The user's own menu, behind their photo. -->
	<Dropdown :options="[{ group: boot.user.full_name, options }]" align="end">
		<button
			type="button"
			class="your-menu -me-1.5 grid size-11 shrink-0 place-items-center rounded-full [&_.text-ink-gray-5]:text-ink-gray-7"
			:aria-label="__('Your menu')"
		>
			<Avatar :label="boot.user.full_name" :image="boot.user.image || undefined" size="lg" />
		</button>
		<template #group-label="{ group }">
			<span class="truncate" dir="auto">{{ group.group }}</span>
		</template>
	</Dropdown>
</template>

<script setup lang="ts">
import { Avatar, Dropdown, type DropdownOption } from "frappe-ui";

import { boot } from "@/boot";

defineProps<{ options: DropdownOption[] }>();
</script>
