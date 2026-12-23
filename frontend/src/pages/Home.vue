<template>
	<PageBody :title="__('Welcome, {0}', [boot.user.first_name])">
		<EmptyState
			drawing="backpack"
			:title="__('Who is going to camp?')"
			:body="
				__(
					'You have not signed up a camper yet. After you do, their week of camp shows here.'
				)
			"
		>
			<Button
				variant="solid"
				size="lg"
				class="main-action min-h-11 px-5"
				route="/register"
				:label="__('See which weeks are open')"
			/>
		</EmptyState>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { boot } from "@/boot";
import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";
</script>
