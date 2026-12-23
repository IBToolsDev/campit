<template>
	<PageBody :title="__('Forms')">
		<EmptyState
			drawing="first-aid"
			:title="__('There is nothing to fill in yet')"
			:body="
				__(
					'After you sign up a camper, the forms that the camp needs show here, such as the health form.'
				)
			"
		/>
	</PageBody>
</template>

<script setup lang="ts">
import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";
</script>
