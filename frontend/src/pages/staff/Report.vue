<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Report an incident. After the send nothing of it is on the phone any more, because the form is gone. -->
	<PageBody :title="__('Report an Incident')">
		<EmptyState
			v-if="isSent"
			role="status"
			drawing="done"
			:title="__('Thank you. The camp has your report.')"
			:body="__('Nobody can read it on this phone.')"
		>
			<Button
				size="lg"
				class="min-h-11"
				:label="__('Write Another Report')"
				@click="isSent = false"
			/>
		</EmptyState>
		<ReportForm v-else @sent="isSent = true" />
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref } from "vue";

import EmptyState from "@/components/EmptyState.vue";
import PageBody from "@/components/PageBody.vue";

import ReportForm from "./report/ReportForm.vue";

const isSent = ref(false);
</script>
