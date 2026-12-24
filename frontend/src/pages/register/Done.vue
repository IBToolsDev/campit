<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody :title="title" class="!pb-0">
		<template #top>
			<Drawing name="done" class="mb-4 self-start" />
		</template>
		<section v-for="lines in people" :key="lines[0].attendee" class="mt-6">
			<h2 class="text-xl-semibold text-ink-gray-9">{{ lines[0].attendee_name }}</h2>
			<ul class="mt-2 divide-y divide-outline-gray-2 border-y border-outline-gray-2">
				<li v-for="line in lines" :key="line.name" class="py-3 text-base text-ink-gray-7">
					<p class="text-lg-medium text-ink-gray-9">{{ line.session_title }}</p>
					<p>{{ formatDays(line.start_date, line.end_date) }}</p>
					<StatusText class="mt-1" v-bind="STATUSES[line.status]" />
				</li>
			</ul>
		</section>
		<section class="space-y-3 py-6 text-p-lg text-ink-gray-7">
			<h2 class="text-xl-semibold text-ink-gray-9">{{ __("What comes next") }}</h2>
			<p v-for="status in waiting" :key="status">
				<StatusText v-bind="STATUSES[status]" /><br />{{ NEXT[status] }}
			</p>
			<p v-for="note in notes" :key="note.name" class="whitespace-pre-line">
				<span class="text-lg-medium text-ink-gray-9">{{ note.title }}</span
				><br />{{ note.confirmation_text }}
			</p>
			<p>{{ __("You find each camp week on Home, with the pass for the first day.") }}</p>
			<a
				v-if="register.give_url"
				:href="register.give_url"
				target="_blank"
				rel="noopener"
				class="inline-flex min-h-11 items-center gap-2 text-lg-medium text-ink-gray-9 underline underline-offset-4"
			>
				{{ __("Help another camper come to camp") }}
				<span class="lucide-external-link size-4" aria-hidden="true" />
			</a>
		</section>
		<BottomAction>
			<Button
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				route="/"
				:label="__('Go to Home')"
			/>
		</BottomAction>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import BottomAction from "@/components/BottomAction.vue";
import Drawing from "@/components/Drawing.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText, { NEXT, STATUSES } from "@/components/StatusText.vue";
import { formatDays } from "@/dates";
import { __ } from "@/translate";

import { cart, endCart } from "./cart";
import type { Status, Step } from "./types";

const props = defineProps<Step>();
endCart();
const registrations = cart.registrations!;

const people = [...new Set(registrations.map((one) => one.attendee))].map((person) =>
	registrations.filter((one) => one.attendee === person)
);
const has = (status: Status) => registrations.some((one) => one.status === status);
const waiting = (["Pending", "Waitlisted"] as const).filter(has);
const title = has("Confirmed")
	? __("You are registered")
	: has("Pending")
	? __("The camp has your registration")
	: __("You are on the waitlist");

/** What the camp says about each week that is sure, such as what to bring. */
const notes = props.register.sessions.filter(
	(session) =>
		session.confirmation_text &&
		registrations.some((one) => one.session === session.name && one.status === "Confirmed")
);
</script>
