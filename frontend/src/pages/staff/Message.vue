<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the camp has to say now: to the families of everyone at camp, or to the staff of a camp week. -->
	<PageBody :key="route.fullPath" :title="title">
		<template #top>
			<BackLink v-if="step" to="/staff/message" />
		</template>
		<UrgentResult v-if="sent" :message="sent" />
		<UrgentForm
			v-else-if="step === 'urgent'"
			@sent="(message) => router.replace(getResultRoute(message))"
		/>
		<StaffForm v-else-if="step === 'staff'" />
		<MessageHome v-else />
	</PageBody>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

import BackLink from "@/components/BackLink.vue";
import PageBody from "@/components/PageBody.vue";
import { __ } from "@/translate";

import { getResultRoute, WAYS } from "./message/message";
import MessageHome from "./message/MessageHome.vue";
import StaffForm from "./message/StaffForm.vue";
import UrgentForm from "./message/UrgentForm.vue";
import UrgentResult from "./message/UrgentResult.vue";

const route = useRoute();
const router = useRouter();
const step = computed(() => route.params.step as "urgent" | "staff" | "");
/** The urgent message whose result shows. */
const sent = computed(() =>
	step.value === "urgent" ? (route.query.sent as string | undefined) : ""
);
const title = computed(
	() => WAYS.find((way) => way.to.endsWith(`/${step.value}`))?.title ?? __("Message")
);
</script>
