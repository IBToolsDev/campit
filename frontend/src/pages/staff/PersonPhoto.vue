<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The face beside a name, or its first letter. The class gives the size. -->
	<Avatar
		class="shrink-0"
		size="3xl"
		:label="name"
		:image="photo || undefined"
		aria-hidden="true"
	/>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";

defineProps<{ name: string; photo?: string | null }>();
</script>
