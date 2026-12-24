<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- An urgent message to the families of everyone at camp. It asks once more before it leaves. -->
	<LoadState :resource="reach">
		<EmptyState
			v-if="!reach.data!.families"
			drawing="tent"
			:title="__('No camper is at camp now')"
			:body="
				__(
					'An urgent message goes to the families of the campers who are here. Write to everybody else from the office.'
				)
			"
		/>
		<form v-else ref="form" class="mt-4 space-y-6" novalidate @submit.prevent="ask">
			<div class="rounded-5 bg-surface-gray-2 px-4 py-3 text-p-base text-ink-gray-8">
				<p class="text-lg-semibold text-ink-gray-9">
					{{ __("At camp now: {0}", [countFamilies(reach.data!.families)]) }}
				</p>
				<p>{{ describeWays(reach.data!) }}</p>
				<p v-if="reach.data!.nobody" class="mt-1">
					{{ __("After you send it, you see whom to call.") }}
				</p>
			</div>
			<ul v-if="reach.data!.problems.length" class="space-y-2">
				<li v-for="one in reach.data!.problems" :key="one">
					<NoteLine icon="lucide-triangle-alert" tone="amber" class="text-p-base">
						{{ one }}
					</NoteLine>
				</li>
			</ul>
			<TextInput
				v-model="subject"
				required
				maxlength="140"
				:label="__('Subject of the email')"
				:error="errors.subject"
			/>
			<Textarea
				v-model="message"
				required
				:rows="7"
				maxlength="2000"
				:label="__('Message')"
				:description="
					__(
						'Say what has happened, whether everyone is safe, and what parents should do. Every family reads it, so name no camper.'
					)
				"
				:error="errors.message"
			/>
			<Button
				type="submit"
				size="lg"
				variant="solid"
				theme="red"
				class="stop-action min-h-12 w-full"
				:label="__('Send to {0}', [reached])"
			/>
		</form>
		<AppSheet v-model:open="isAsking" :title="__('Send it to {0} now?', [reached])">
			<div class="space-y-5">
				<p class="text-p-lg text-ink-gray-7">
					{{ __("It leaves at once, and nobody can take it back.") }}
				</p>
				<MessageText :subject="subject" :message="message" />
				<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
				<div class="space-y-2">
					<Button
						size="lg"
						variant="solid"
						theme="red"
						class="stop-action min-h-12 w-full"
						:loading="isSending"
						:label="__('Yes, Send It Now')"
						@click="send"
					/>
					<Button
						size="lg"
						variant="ghost"
						class="min-h-11 w-full"
						:label="__('Go back')"
						@click="isAsking = false"
					/>
				</div>
			</div>
		</AppSheet>
	</LoadState>
</template>

<script setup lang="ts">
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, reactive, ref, useTemplateRef, watch } from "vue";

import { getErrorText, post, useKey, useRead } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import NoteLine from "../gate/NoteLine.vue";
import { countFamilies, describeWays, useUnsent, type FirstReach } from "./message";
import MessageText from "./MessageText.vue";

/** The name of the message that left. */
const emit = defineEmits<{ sent: [message: string] }>();

const reach = useRead<FirstReach>("campit.urgent.get_reach");
const form = useTemplateRef<HTMLElement>("form");
const subject = ref("");
const message = ref("");
watch(
	() => reach.data,
	(first) => first && ([subject.value, message.value] = [first.subject, first.message])
);

const reached = computed(() => countFamilies(reach.data!.families - reach.data!.nobody));
const errors = reactive({ subject: "", message: "" });
const problem = ref("");
const isAsking = ref(false);
const isSending = ref(false);
const getKey = useKey();

function ask() {
	const [question] = reach.data!.message.split("\n");
	const lines = message.value.split("\n").map((line) => line.trim());
	const isUnanswered = !message.value.trim() || lines.includes(question!.trim());
	errors.subject = subject.value.trim() ? "" : __("Write a subject.");
	errors.message = isUnanswered ? __("Write what has happened.") : "";
	if (errors.subject || errors.message) return showError(form.value);
	problem.value = "";
	isAsking.value = true;
}

let isSent = false;
useUnsent(() => !isSent && !!reach.data && message.value !== reach.data.message);

async function send() {
	problem.value = "";
	isSending.value = true;
	const change = { subject: subject.value, message: message.value };
	try {
		const name = await post<string>("campit.urgent.send_urgent", {
			...change,
			send_key: getKey(change),
		});
		isSent = true;
		emit("sent", name);
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
