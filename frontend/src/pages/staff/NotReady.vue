<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A screen that is on its way. Each one takes this out when it has its own content. -->
	<PageBody :title="title">
		<EmptyState
			v-bind="{ drawing }"
			:title="__('Not ready yet')"
			:body="__('This screen comes with the next version of Campit.')"
		/>
	</PageBody>
</template>

<script setup lang="ts">
import type { DrawingName } from "@/components/Drawing.vue";
import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";

defineProps<{ title: string; drawing: DrawingName }>();
</script>
