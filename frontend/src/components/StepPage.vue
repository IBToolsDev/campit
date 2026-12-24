<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One step of Register or of the health form, or a whole form: where the family is, one thing to do, and one
	     button in reach of the thumb. -->
	<form class="contents" novalidate @submit.prevent="emit('next')">
		<PageBody :title="title" class="!pb-0">
			<template #top>
				<div class="flex items-center justify-between">
					<BackLink v-if="back" :to="back" />
					<p v-if="step" class="flex min-h-11 items-center text-base text-ink-gray-6">
						{{ __("Step {0} of {1}", [step, steps!]) }}
					</p>
				</div>
			</template>
			<div class="space-y-6 py-5">
				<slot />
			</div>
			<BottomAction>
				<p v-if="problem" role="alert" class="pb-3 text-base text-ink-red-7">
					{{ problem }}
				</p>
				<Button
					type="submit"
					variant="solid"
					size="lg"
					class="main-action min-h-12 w-full"
					:label="action"
					:loading="isBusy"
					:loading-text="busyText"
				/>
				<slot name="action" />
			</BottomAction>
		</PageBody>
	</form>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import BackLink from "@/components/BackLink.vue";
import BottomAction from "@/components/BottomAction.vue";
import PageBody from "@/components/PageBody.vue";

defineProps<{
	title: string;
	step?: number;
	steps?: number;
	back?: string;
	action: string;
	problem?: string;
	isBusy?: boolean;
	busyText?: string;
}>();
const emit = defineEmits<{ next: [] }>();
</script>
