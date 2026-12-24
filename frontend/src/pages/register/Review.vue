<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="__('Is everything right?')"
		:step="step"
		:steps="steps"
		:back="back"
		:action="__('Register now')"
		:problem="problem"
		:is-busy="isSending"
		:busy-text="__('Registering...')"
		@next="send"
	>
		<section v-for="one in people" :key="one.name">
			<div class="flex items-center justify-between gap-3">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ one.full_name }}</h2>
				<RouterLink
					to="/register/sessions"
					class="inline-flex min-h-11 items-center text-base-medium text-ink-gray-7 underline underline-offset-4"
					:aria-label="__('Change the camp weeks of {0}', [one.first_name])"
				>
					{{ __("Change") }}
				</RouterLink>
			</div>
			<ul class="divide-y divide-outline-gray-2 border-y border-outline-gray-2">
				<li
					v-for="line in lines.filter(({ attendee }) => attendee === one.name)"
					:key="line.session"
					class="py-4 text-base text-ink-gray-7"
				>
					<p class="text-lg-medium text-ink-gray-9">{{ line.place.title }}</p>
					<p>{{ formatDays(line.place.start_date, line.place.end_date) }}</p>
					<p v-if="line.selection || line.items.length">
						{{ [line.selection, ...line.items].filter(Boolean).join(", ") }}
					</p>
					<p v-if="register.group?.session === line.session">
						{{
							register.group.travels_together
								? __("Travels home with {0}", [register.group.organization])
								: __("With {0}", [register.group.organization])
						}}
					</p>
					<StatusText class="mt-1.5" v-bind="getExpected(line)" />
					<div
						v-if="getRefusal(line)"
						class="refusal mt-3 rounded-5 border border-outline-red-3 p-3 text-ink-gray-8"
						role="alert"
					>
						<p>{{ getRefusal(line)!.message }}</p>
						<Button
							size="lg"
							class="mt-2 min-h-11"
							:label="__('Fix it')"
							@click="mend(getRefusal(line)!)"
						/>
					</div>
				</li>
			</ul>
		</section>
	</StepPage>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, nextTick, ref } from "vue";
import { useRouter } from "vue-router";

import StatusText, { STATUSES } from "@/components/StatusText.vue";
import { formatDays } from "@/dates";
import { __ } from "@/translate";

import { cart, getLines, isAboutQuestions, refusals, type Line, type Refusal } from "./cart";
import { placeOrder } from "./order";
import StepPage from "./StepPage.vue";
import type { Step } from "./types";

const props = defineProps<Step>();
const router = useRouter();
const isSending = ref(false);
const problem = ref("");

const lines = computed(() => getLines(props.register));
const people = computed(() =>
	[...props.register.children, ...props.register.people].filter((one) =>
		lines.value.some((line) => line.attendee === one.name)
	)
);

/** What the family can expect. The server decides when it takes the order. */
function getExpected(line: Line) {
	const choice = props.register.choices[line.attendee][line.session];
	const isFull = line.selection
		? choice.full_selections.includes(line.selection)
		: choice.state === "Waitlist";
	if (isFull) return { ...STATUSES.Waitlisted, label: __("Goes on the waitlist") };
	if (choice.needs_approval)
		return { ...STATUSES.Pending, label: __("The camp looks at it first") };
	// Another family, or the next line of this one, can take the last place first.
	if (choice.state === "Few left")
		return { ...STATUSES.Confirmed, label: __("Confirmed if a place is still free") };
	return { ...STATUSES.Confirmed, label: __("Confirmed at once") };
}

const getRefusal = (line: Line) =>
	refusals.value.find(
		({ attendee, session }) => attendee === line.attendee && session === line.session
	);

async function send() {
	problem.value = "";
	isSending.value = true;
	const answer = await placeOrder(props.register);
	isSending.value = false;
	if (answer === true) return router.replace("/register/done");
	problem.value = answer;
	// The group may be closed, and then its code leaves the cart.
	if (cart.join_code) await props.reload();
	await nextTick();
	document.querySelector(".refusal")?.scrollIntoView({ block: "center" });
}

/** To the place where the family can change what was refused, with what the server says now. */
async function mend(refusal: Refusal) {
	await props.reload();
	if (isAboutQuestions(refusal)) return router.push(`/register/questions/${refusal.attendee}`);
	router.push(cart.people.length ? "/register/sessions" : "/register");
}
</script>
