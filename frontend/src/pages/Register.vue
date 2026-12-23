<template>
	<PageBody :title="__('Register')">
		<EmptyState
			drawing="tent"
			:title="__('No camp week is open for registration yet')"
			:body="__('When the camp opens a week, you can sign up your campers here.')"
		/>
	</PageBody>
</template>

<script setup lang="ts">
import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";
</script>
