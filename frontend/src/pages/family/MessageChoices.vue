<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What this user hears from the camp by email and by text. Each switch saves at once. -->
	<div class="divide-y divide-outline-gray-2 rounded-6 border border-outline-gray-2">
		<p v-if="messages.is_email_blocked" class="p-4 text-p-base text-ink-gray-8">
			{{
				__(
					"The camp cannot send emails to {0}, because this address was unsubscribed from all of them. To get them again, please call the camp.",
					[messages.email || ""]
				)
			}}
		</p>
		<template v-for="purpose in messages.purposes" :key="purpose.purpose">
			<div v-if="purpose.is_fixed" class="p-4">
				<div class="flex items-center justify-between gap-3">
					<p data-slot="label">{{ __("Email: {0}", [__(purpose.purpose)]) }}</p>
					<p class="shrink-0 text-base text-ink-gray-6">{{ __("Always on") }}</p>
				</div>
				<p data-slot="description" class="mt-0.5 text-ink-gray-6">
					{{ __(purpose.description || "") }}
				</p>
			</div>
			<Switch
				v-else
				padded
				size="md"
				class="!rounded-none !p-4"
				:label="__('Email: {0}', [__(purpose.purpose)])"
				:description="__(purpose.description || '')"
				:model-value="purpose.is_on"
				@update:model-value="
					change($event, (isOn) => (purpose.is_on = isOn), {
						emails: { [purpose.purpose]: $event },
					})
				"
			/>
		</template>
		<Switch
			v-if="messages.phone"
			padded
			size="md"
			class="!rounded-none !p-4"
			:label="__('Text me about camp')"
			:model-value="messages.texts"
			@update:model-value="
				change($event, (isOn) => (messages.texts = isOn), { texts: $event })
			"
		>
			<template #description>
				<span class="mb-1 block text-ink-gray-8">
					{{ __("Texts go to {0}.", [messages.phone]) }}
				</span>
				{{ messages.text_terms }}
			</template>
		</Switch>
		<div v-else class="p-4">
			<p data-slot="label">{{ __("Text me about camp") }}</p>
			<p data-slot="description" class="mt-0.5 text-ink-gray-6">
				{{ __("First add your mobile phone to your details above.") }}
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { Switch, toast } from "frappe-ui";

import { getErrorText, useChange } from "@/api";
import { __ } from "@/translate";

import type { Messages } from "./types";

type Change = { emails?: Record<string, boolean>; texts?: boolean };

const messages = defineModel<Messages>({ required: true });
const { submit } = useChange<Messages, Change>("campit.family.save_preferences");

/** One after the other, so that the last tap wins. */
let last = Promise.resolve();

function change(isOn: boolean, set: (isOn: boolean) => void, values: Change) {
	set(isOn);
	last = last.then(async () => {
		try {
			await submit(values);
		} catch (error) {
			set(!isOn);
			toast.error(getErrorText(error));
		}
	});
}
</script>
