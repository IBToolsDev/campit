<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A short form or a choice over the page: from the bottom of a phone, in the middle of a wide screen. -->
	<component :is="isMobile ? BottomSheet : Dialog" v-model:open="isOpen" :title="title">
		<div :class="{ 'px-5 pb-6': isMobile }">
			<slot />
		</div>
	</component>
</template>

<script setup lang="ts">
import { BottomSheet, Dialog } from "frappe-ui";

import { useIsMobile } from "@/layouts/useIsMobile";

defineProps<{ title: string }>();
const isOpen = defineModel<boolean>("open", { required: true });
const isMobile = useIsMobile();
</script>
