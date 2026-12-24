<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Staff: how far the application is, or the application itself in two steps. -->
	<Overview v-if="!step" />
	<Apply v-else :step="step" />
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import Apply from "./serve/Apply.vue";
import Overview from "./serve/Overview.vue";

const route = useRoute();
const step = computed(() => route.params.step as "apply" | "referees" | "");
</script>
