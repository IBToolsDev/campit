<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A message to everyone who serves in a camp week, by email or by text. -->
	<EmptyState
		v-if="sentTo"
		role="status"
		drawing="done"
		:title="__('Your message is on its way')"
		:body="__('It goes to {0} of the staff.', [sentTo])"
	>
		<Button
			size="lg"
			class="min-h-11"
			:label="__('Write Another Message')"
			@click="writeAnother"
		/>
	</EmptyState>
	<form v-else ref="form" class="mt-4 space-y-6" novalidate @submit.prevent="send">
		<ChoiceField
			v-if="weeks.length > 1"
			v-model="session"
			:label="__('Which camp week?')"
			:choices="weeks.map((week) => ({ value: week.name, label: week.title }))"
		/>
		<p v-else class="text-p-lg text-ink-gray-7">{{ weeks[0]!.title }}</p>
		<LoadState :resource="reach">
			<ChoiceField v-model="channel" :label="__('How?')" :choices="channels" />
			<details v-if="way?.missed.length" class="text-p-base text-ink-gray-7">
				<summary class="flex min-h-11 cursor-pointer items-center gap-2 text-ink-gray-8">
					<span class="lucide-chevron-down size-4 shrink-0" aria-hidden="true" />
					{{ __("Who does not get it: {0}", [way.missed.length]) }}
				</summary>
				<ul class="space-y-1 ps-6">
					<li v-for="one in way.missed" :key="one.name">
						<span class="text-ink-gray-9">{{ one.name }}</span>
						· {{ one.reason }}
					</li>
				</ul>
			</details>
			<TextInput
				v-if="channel === 'Email'"
				v-model="subject"
				required
				maxlength="140"
				:label="__('Subject')"
				:error="errors.subject"
			/>
			<Textarea
				v-model="message"
				required
				:rows="6"
				maxlength="2000"
				:label="__('Message')"
				:error="errors.message"
			/>
			<div class="space-y-3">
				<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
				<Button
					type="submit"
					size="lg"
					variant="solid"
					class="min-h-12 w-full"
					:class="{ 'main-action': canSend }"
					:disabled="!canSend"
					:loading="isSending"
					:label="__('Send to {0} of the Staff', [way?.count ?? 0])"
				/>
			</div>
		</LoadState>
	</form>
</template>

<script setup lang="ts">
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, reactive, ref, useTemplateRef, watch } from "vue";

import { getErrorText, post, useKey, useRead } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import { weeks } from "../staff";
import { useUnsent } from "./message";

type Channel = "Email" | "Text Message";
interface Way {
	count: number;
	/** Why the camp can send none now. */
	problem: string | null;
	missed: { name: string; reason: string }[];
}

const form = useTemplateRef<HTMLElement>("form");
/** Empty until the camp has named the first camp week with staff. */
const session = ref("");
const channel = ref<Channel>("Email");
const subject = ref("");
const message = ref("");
const errors = reactive({ subject: "", message: "" });
const problem = ref("");
const isSending = ref(false);
const sentTo = ref(0);
let getKey = useKey();
useUnsent(() => !sentTo.value && !!message.value.trim());

const reach = useRead<{ session: string; staff: number; ways: Record<Channel, Way> }>(
	"campit.urgent.get_staff_reach",
	() => ({ session: session.value })
);
watch(session, (_new, before) => before && reach.reload());
watch(
	() => reach.data,
	(data) => (session.value ||= data?.session ?? "")
);

const way = computed(() => reach.data?.ways[channel.value]);
const canSend = computed(() => !!way.value && !way.value.problem && way.value.count > 0);
const channels = computed(() =>
	[
		{ value: "Email" as const, label: __("Email") },
		{ value: "Text Message" as const, label: __("Text message") },
	].map((choice) => {
		const { staff, ways } = reach.data!;
		const { problem, count } = ways[choice.value];
		const gets = staff
			? __("{0} of {1} get it", [count, staff])
			: __("Nobody serves in this camp week.");
		return { ...choice, description: problem ?? gets };
	})
);

async function send() {
	errors.subject =
		channel.value !== "Email" || subject.value.trim() ? "" : __("Write a subject.");
	errors.message = message.value.trim() ? "" : __("Write a message.");
	if (errors.subject || errors.message) return showError(form.value);
	problem.value = "";
	isSending.value = true;
	const change = {
		session: session.value,
		channel: channel.value,
		subject: subject.value,
		message: message.value,
	};
	try {
		await post("campit.urgent.message_staff", { ...change, send_key: getKey(change) });
		sentTo.value = way.value!.count;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}

function writeAnother() {
	sentTo.value = 0;
	subject.value = message.value = "";
	getKey = useKey();
}
</script>
