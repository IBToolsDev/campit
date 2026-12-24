<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The one question before a registration is cancelled: why. -->
	<AppSheet v-model:open="isOpen" :title="__('Cancel this registration?')">
		<form class="space-y-5" novalidate @submit.prevent="cancel">
			<p class="text-p-lg text-ink-gray-7">
				<span class="text-lg-medium text-ink-gray-9">{{ card.attendee_name }}</span
				><br />{{ card.session_title }}, {{ formatDays(card.start_date, card.end_date) }}
			</p>
			<p v-if="card.cancelling" class="text-p-lg text-ink-gray-8">
				<template v-if="card.cancelling.kept">
					{{
						__("The camp keeps {0} of what you paid.", [
							formatMoney(card.cancelling.kept),
						])
					}}
				</template>
				<template v-if="card.cancelling.back">
					{{ __("{0} goes back to your account.", [formatMoney(card.cancelling.back)]) }}
				</template>
			</p>
			<fieldset>
				<legend data-slot="label" class="mb-2">{{ __("Why?") }}</legend>
				<label
					v-for="one in reasons"
					:key="one.value"
					class="flex min-h-12 cursor-pointer items-center gap-3 text-lg text-ink-gray-8"
				>
					<input
						v-model="reason"
						type="radio"
						name="reason"
						class="size-5 border-outline-gray-5 bg-surface-base text-accent"
						:value="one.value"
					/>
					{{ one.label }}
				</label>
			</fieldset>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<div class="space-y-2">
				<Button
					type="submit"
					variant="solid"
					theme="red"
					size="lg"
					class="stop-action min-h-12 w-full"
					:loading="isSending"
					:label="__('Cancel registration')"
				/>
				<Button
					size="lg"
					variant="ghost"
					class="min-h-11 w-full"
					:label="__('Keep it')"
					@click="isOpen = false"
				/>
			</div>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { ref, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import { formatDays } from "@/dates";
import { formatMoney } from "@/money";
import { __ } from "@/translate";

import type { Card, Home } from "./types";

const props = defineProps<{ card: Card; reasons: Home["cancel_reasons"] }>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ cancelled: [] }>();

const reason = ref("");
const problem = ref("");
const isSending = ref(false);
watch(isOpen, () => (problem.value = reason.value = ""));

const { submit } = useChange<null, { registration: string; reason: string }>(
	"campit.home.cancel_registration"
);

async function cancel() {
	problem.value = reason.value ? "" : __("Choose a reason.");
	if (problem.value) return;
	isSending.value = true;
	try {
		await submit({ registration: props.card.registration, reason: reason.value });
		isOpen.value = false;
		toast.success(
			__("{0} is no longer registered for {1}.", [
				props.card.attendee_name,
				props.card.session_title,
			])
		);
		emit("cancelled");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
