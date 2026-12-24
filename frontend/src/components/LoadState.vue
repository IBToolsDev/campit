<template>
	<!-- What shows around a read, such as frappe-ui's useCall(): a campfire while it waits, a plain message with
	     Try again when it fails, and the slot once the data is there. New data keeps the page on screen. -->
	<slot v-if="resource.data" />
	<EmptyState
		v-else-if="resource.error"
		role="alert"
		drawing="cloud"
		:title="__('This page did not load')"
		:body="
			reason ||
			__('Please try again. If it still does not load, check your internet connection.')
		"
	>
		<Button size="lg" class="min-h-11" :label="__('Try again')" @click="resource.reload?.()" />
	</EmptyState>
	<div v-else class="is-loading is-late m-auto [&_.drawing]:w-32" role="status">
		<Drawing name="campfire" />
		<span class="sr-only">{{ __("Loading") }}</span>
	</div>
</template>

<script setup lang="ts">
import { Button, FrappeResponseError } from "frappe-ui";
import { computed } from "vue";

import { getErrorText } from "@/api";
import Drawing from "./Drawing.vue";
import EmptyState from "./EmptyState.vue";

const props = defineProps<{
	resource: { data: unknown; error?: unknown; reload?: () => unknown };
}>();

/** Why the camp refused, such as that a parent has to do this. */
const reason = computed(() => {
	const { error } = props.resource;
	const isRefusal =
		error instanceof FrappeResponseError &&
		["PermissionError", "ValidationError"].includes(error.type);
	return isRefusal && getErrorText(error);
});
</script>
