<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Every camper of the camp week, for whoever stands at the water. Those without a test come first. -->
	<PageBody :title="__('Swim Levels')">
		<template #top>
			<BackLink to="/staff/cabin" />
		</template>
		<TextInput
			v-model="search"
			type="search"
			class="mt-4"
			autocomplete="off"
			:label="__('Search for a name')"
		/>
		<SwimList v-for="week in weeks" :key="week.name" :week="week" :search="search" />
	</PageBody>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { ref } from "vue";

import BackLink from "@/components/BackLink.vue";
import PageBody from "@/components/PageBody.vue";
import { __ } from "@/translate";

import SwimList from "./cabin/SwimList.vue";
import { weeks } from "./staff";

const search = ref("");
</script>
