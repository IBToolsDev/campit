<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The link and the code with which families join, and the ways to send them. -->
	<section :aria-label="__('Invite your families')">
		<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Invite your families") }}</h2>
		<p class="mt-1 text-p-lg text-ink-gray-7">
			{{ __("They open this link, or type the group code when they register.") }}
		</p>
		<dl class="mt-3 rounded-5 bg-surface-gray-2 px-4 py-3 text-base">
			<dt class="text-ink-gray-7">{{ __("Link") }}</dt>
			<dd class="select-all break-all text-lg text-ink-gray-9">
				<bdi>{{ link }}</bdi>
			</dd>
			<dt class="mt-3 text-ink-gray-7">{{ __("Group code") }}</dt>
			<dd class="select-all text-2xl-semibold tracking-widest text-ink-gray-9">
				<bdi>{{ code }}</bdi>
			</dd>
		</dl>
		<div class="mt-4 flex flex-wrap gap-3">
			<Button
				size="lg"
				variant="solid"
				class="main-action min-h-11"
				:icon-left="canShare ? 'lucide-share-2' : 'lucide-copy'"
				:label="canShare ? __('Share the link') : __('Copy the link')"
				@click="share"
			/>
			<Button
				size="lg"
				class="min-h-11"
				icon-left="lucide-mail"
				:label="__('Invite by email')"
				@click="isOpen = true"
			/>
		</div>
		<ChangeSheet
			v-model:open="isOpen"
			:title="__('Invite by email')"
			:action="__('Send the emails')"
			:check="() => (addresses.length ? '' : __('Enter an email address.'))"
			:send="() => submit({ group, emails: addresses })"
			:thanks="__('The emails are on their way.')"
			@changed="typed = ''"
		>
			<template #default="{ problem }">
				<Textarea
					v-model="typed"
					:rows="6"
					autocomplete="off"
					autocapitalize="off"
					spellcheck="false"
					inputmode="email"
					required
					:label="__('Email addresses')"
					:description="
						__('One on each line. Each one gets an email with the link of the group.')
					"
					:error="problem"
				/>
			</template>
		</ChangeSheet>
	</section>
</template>

<script setup lang="ts">
import { Button, Textarea, toast } from "frappe-ui";
import { computed, ref } from "vue";

import { useChange } from "@/api";
import { __ } from "@/translate";

import ChangeSheet from "./ChangeSheet.vue";

const props = defineProps<{ group: string; code: string; organization: string }>();

const link = computed(() => `${window.location.origin}/camp/join/${props.code}`);
/** A phone offers the apps in which the families of the group write to each other. */
const canShare = "share" in navigator;

const isOpen = ref(false);
const typed = ref("");
const addresses = computed(() => typed.value.split(/[\s,;]+/).filter(Boolean));
const { submit } = useChange<null, { group: string; emails: string[] }>(
	"campit.groups.invite_families"
);

async function share() {
	try {
		if (canShare) await navigator.share({ title: props.organization, url: link.value });
		else {
			await navigator.clipboard.writeText(link.value);
			toast.success(__("Copied"));
		}
	} catch (error) {
		// Someone who closes the list of apps has changed their mind.
		if ((error as Error).name !== "AbortError")
			toast.error(__("Please hold your finger on the link, and copy it."));
	}
}
</script>
