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
			<div v-else>
				<Switch
					padded
					size="md"
					class="!rounded-none !p-4"
					:label="__('Email: {0}', [__(purpose.purpose)])"
					:description="__(purpose.description || '')"
					:model-value="purpose.is_on"
					@update:model-value="choose(purpose, $event)"
				/>
				<!-- The switch is off, and one email of its kind comes all the same. -->
				<div
					v-if="purpose.can_refuse && !purpose.is_on"
					class="flex flex-wrap items-center justify-between gap-3 px-4 pb-4"
				>
					<p class="min-w-0 flex-1 basis-56 text-p-base text-ink-gray-7">
						{{
							__(
								"After a season at camp, the camp may still send you an invitation to the next one."
							)
						}}
					</p>
					<Button size="lg" class="min-h-11" @click="refuse(purpose)">
						{{ __("Don't Invite Me") }}
					</Button>
				</div>
			</div>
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
import { Button, Switch, toast } from "frappe-ui";
import { computed, reactive } from "vue";

import { getErrorText, useChange } from "@/api";
import { __ } from "@/translate";

import type { Messages } from "./types";

type Purpose = Messages["purposes"][number];
type Change = { emails?: Record<string, boolean>; texts?: boolean };

const stored = defineModel<Messages>({ required: true });
/** What the server sent is not reactive by itself, and a switch that did not save has to go back. */
const messages = computed(() => reactive(stored.value));
const { submit } = useChange<Messages, Change>("campit.family.save_preferences");

/** One after the other, so that the last tap wins. */
let last = Promise.resolve();

function change(isOn: boolean, set: (isOn: boolean) => void, values: Change) {
	set(isOn);
	last = last.then(async () => {
		try {
			const saved = await submit(values);
			// An answer about the news decides about the invitation too.
			for (const purpose of messages.value.purposes) {
				const now = saved?.purposes.find((row) => row.purpose === purpose.purpose);
				purpose.can_refuse = Boolean(now?.can_refuse);
			}
		} catch (error) {
			set(!isOn);
			toast.error(getErrorText(error));
		}
	});
}

function choose(purpose: Purpose, isOn: boolean) {
	change(isOn, (value) => (purpose.is_on = value), { emails: { [purpose.purpose]: isOn } });
}

/** The switch is off already, so this no has a button of its own. */
function refuse(purpose: Purpose) {
	change(false, (value) => (purpose.can_refuse = value), {
		emails: { [purpose.purpose]: false },
	});
	last = last.then(() => {
		if (!purpose.can_refuse) toast.success(__("The camp will not invite you."));
	});
}
</script>
