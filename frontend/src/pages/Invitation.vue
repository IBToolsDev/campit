<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Another family put this user's address on someone in their household. Nobody joins one by themselves:
	     whoever typed a wrong address would see the children of a stranger. -->
	<div class="page flex min-h-full flex-col px-5">
		<EmptyState is-page drawing="postcard" :title="__('Is this your family?')" :body="who">
			<p class="mx-auto mb-6 max-w-sm text-p-lg text-ink-gray-6">
				{{
					__(
						"If you say yes, you share one household at camp. The parents in it see and change its children, also those that you add."
					)
				}}
			</p>
			<p v-if="problem" role="alert" class="mb-4 text-base text-ink-red-7">{{ problem }}</p>
			<div class="mx-auto flex max-w-sm flex-col gap-3">
				<Button
					variant="solid"
					size="lg"
					class="main-action min-h-12"
					:loading="answer === true"
					:label="__('Yes, this is my family')"
					@click="send(true)"
				/>
				<Button
					size="lg"
					class="min-h-12"
					:loading="answer === false"
					:label="__('No, I am not in this family')"
					@click="send(false)"
				/>
			</div>
		</EmptyState>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref } from "vue";

import { getErrorText, useChange } from "@/api";
import { boot, type Invitation } from "@/boot";
import EmptyState from "@/components/EmptyState.vue";
import { __ } from "@/translate";

document.title = `${__("Is this your family?")} · ${boot.camp.name}`;

const { person, family_name, adults } = boot.account as Invitation;
const names = new Intl.ListFormat(document.documentElement.lang).format(adults);
const who = names
	? __("You were added to the household {0}, with {1}.", [family_name, names])
	: __("You were added to the household {0}.", [family_name]);

const problem = ref("");
/** The answer that is on its way. */
const answer = ref<boolean>();

const { submit } = useChange<null, { person: string; is_my_family: boolean }>(
	"campit.accounts.answer_invitation"
);

async function send(isMyFamily: boolean) {
	if (answer.value !== undefined) return;
	answer.value = isMyFamily;
	problem.value = "";
	try {
		await submit({ person, is_my_family: isMyFamily });
		// The app opens now, or asks who this user is.
		window.location.reload();
	} catch (error) {
		problem.value = getErrorText(error);
		answer.value = undefined;
	}
}
</script>
