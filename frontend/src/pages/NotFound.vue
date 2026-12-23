<template>
	<PageBody :title="__('Not found')">
		<EmptyState
			drawing="signpost"
			:title="__('This page is not here')"
			:body="__('The address may have a mistake in it, or the page has moved.')"
		>
			<Button size="lg" class="min-h-11 px-5" route="/" :label="__('Go to Home')" />
		</EmptyState>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";
</script>
