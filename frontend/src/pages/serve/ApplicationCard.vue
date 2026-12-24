<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- How far the application is, and which referees have answered. Never what one of them wrote. -->
	<section
		class="rounded-5 border border-outline-gray-3 px-4 py-4 text-base text-ink-gray-7"
		aria-labelledby="application"
	>
		<div class="flex items-start gap-3">
			<span
				class="mt-0.5 size-6 shrink-0"
				:class="ICONS[application.stage]"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<h2 id="application" class="text-lg-semibold text-ink-gray-9">
					{{ application.text }}
				</h2>
				<p>{{ __("You applied on {0}.", [formatDay(application.sent_on)]) }}</p>
				<ContactLinks v-if="needsCall" v-bind="contact" />
			</div>
		</div>

		<template v-if="application.referees.length && application.can_withdraw">
			<h3 class="mt-5 text-lg-medium text-ink-gray-9">{{ __("Your referees") }}</h3>
			<ul class="mt-1 divide-y divide-outline-gray-2">
				<li
					v-for="(referee, number) in application.referees"
					:key="number"
					class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3"
				>
					<span class="min-w-0 break-words text-lg text-ink-gray-9">
						{{ referee.name }}
					</span>
					<StatusText v-bind="referee.is_answered ? ANSWERED : WAITING" />
				</li>
			</ul>
			<p v-if="isWaiting" class="text-p-base">
				{{
					__(
						"The camp writes an email to each of them. If one of them finds none, please call the camp."
					)
				}}
			</p>
		</template>

		<Button
			v-if="application.can_withdraw"
			size="lg"
			variant="ghost"
			class="-ms-3 mt-3 min-h-11"
			:label="__('Withdraw your application')"
			@click="isAsking = true"
		/>
		<WithdrawSheet
			v-model:open="isAsking"
			:application="application"
			@withdrawn="emit('withdrawn')"
		/>
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import ContactLinks from "@/components/ContactLinks.vue";
import StatusText from "@/components/StatusText.vue";
import { formatDay } from "@/dates";
import { __ } from "@/translate";

import type { Application, Stage, StaffPage } from "./types";
import WithdrawSheet from "./WithdrawSheet.vue";

const props = defineProps<{ application: Application; contact: StaffPage["contact"] }>();
const emit = defineEmits<{ withdrawn: [] }>();

const ICONS: Record<Stage, string> = {
	Applied: "lucide-mail-check text-ink-green-8",
	Interview: "lucide-message-circle text-ink-amber-8",
	Offered: "lucide-hand-heart text-ink-green-8",
	Hired: "lucide-circle-check text-ink-green-8",
	"Not Hired": "lucide-circle-minus text-ink-gray-7",
};
const ANSWERED = {
	label: __("Answered"),
	icon: "lucide-circle-check",
	ink: "text-ink-green-8",
};
const WAITING = { label: __("Waiting"), icon: "lucide-hourglass", ink: "text-ink-amber-8" };

const needsCall = computed(() => ["Offered", "Not Hired"].includes(props.application.stage));
const isWaiting = computed(() => props.application.referees.some((one) => !one.is_answered));
const isAsking = ref(false);
</script>
