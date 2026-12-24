<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody :title="__('Staff')">
		<LoadState :resource="page">
			<ApplicationCard
				v-if="page.data!.application"
				class="mt-5"
				:application="page.data!.application"
				:contact="page.data!.contact"
				@withdrawn="page.reload()"
			/>
			<EmptyState
				v-else
				drawing="whistle"
				:title="__('Would you like to serve at camp?')"
				:body="
					page.data!.can_apply
						? __('Tell the camp about yourself. After that, you read here how it goes on.')
						: __('The camp takes no application from you here now. Please call the camp.')
				"
			>
				<Button
					v-if="page.data!.can_apply"
					variant="solid"
					size="lg"
					class="main-action min-h-11 px-5"
					route="/serve/apply"
					:label="__('Apply to serve')"
				/>
				<ContactLinks v-else v-bind="page.data!.contact" />
			</EmptyState>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { useRead } from "@/api";
import ContactLinks from "@/components/ContactLinks.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";

import ApplicationCard from "./ApplicationCard.vue";
import type { StaffPage } from "./types";

const page = useRead<StaffPage>("campit.staff_applications.get_staff_page");
</script>
