<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the nurse still has to finish after a camp week: medicines that nobody gave back, and visits without an
	     end. The names show after a tap, because Me is a page that anyone may look at over her shoulder. -->
	<section class="rounded-6 border border-outline-amber-3 p-4 text-start" :aria-labelledby="id">
		<h2 :id="id" class="text-xl-semibold text-ink-gray-9">{{ __("Still open") }}</h2>
		<p class="mt-1 text-p-base text-ink-gray-7">
			{{ __("Medicines and visits of a camp week that is over: {0}", [count]) }}
		</p>
		<Button
			v-if="!isShown"
			size="lg"
			class="mt-3 min-h-11"
			:label="__('Show Them')"
			@click="isShown = true"
		/>
		<StillOpenList v-else @changed="staff.reload()" />
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref, useId } from "vue";

import { __ } from "@/translate";

import { staff } from "../staff";
import StillOpenList from "./StillOpenList.vue";

defineProps<{ count: number }>();

const id = useId();
const isShown = ref(false);
</script>
