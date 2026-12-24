<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Someone in the household. A tap changes them, where this user may. -->
	<component
		:is="person.can_edit ? 'button' : 'div'"
		:type="person.can_edit ? 'button' : undefined"
		class="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-start"
		:class="{ 'hover:bg-surface-gray-2 active:bg-surface-gray-3': person.can_edit }"
	>
		<Avatar
			class="size-11 shrink-0 text-lg-medium"
			:label="person.full_name"
			:image="person.photo || undefined"
			aria-hidden="true"
		/>
		<span class="min-w-0 flex-1">
			<span class="block break-words text-lg-medium text-ink-gray-9">
				{{ person.is_you ? __("{0} (you)", [person.full_name]) : person.full_name }}
			</span>
			<span
				v-for="line in lines"
				:key="line"
				class="block break-words text-p-base text-ink-gray-6"
			>
				{{ line }}
			</span>
		</span>
		<span
			v-if="person.can_edit"
			class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
		/>
	</component>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";

import type { Person } from "./types";

defineProps<{ person: Person; lines: string[] }>();
</script>
