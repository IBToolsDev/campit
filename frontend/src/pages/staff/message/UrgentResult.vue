<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What became of an urgent message, and whom the camp has to call: first the campers for whom nobody got it. -->
	<LoadState :resource="result">
		<p class="mt-1 text-base text-ink-gray-7">
			{{ data.sent_by }} · {{ formatMoment(data.sent_at) }}
		</p>
		<div role="status" class="mt-4 rounded-5 border border-outline-gray-3 px-4 py-3">
			<p class="flex items-center gap-2 text-lg-semibold" :class="state.ink">
				<span class="size-5 shrink-0" :class="state.icon" aria-hidden="true" />
				{{ state.title }}
			</p>
			<p class="text-p-base text-ink-gray-7">{{ describeWays(data) }}</p>
		</div>
		<div v-if="data.can_send_again" class="mt-4 space-y-3">
			<p class="text-p-base text-ink-gray-8">
				{{ __("Some emails or texts did not go out.") }}
			</p>
			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				size="lg"
				variant="outline"
				class="min-h-12 w-full"
				:loading="isSending"
				:label="__('Send to Them Again')"
				@click="sendAgain"
			/>
		</div>

		<section v-for="part in parts" :key="part.kind" class="mt-7">
			<h2
				class="text-xl-semibold"
				:class="part.kind === 'nobody' ? 'text-ink-red-8' : 'text-ink-gray-9'"
			>
				{{ part.title }}
			</h2>
			<p class="text-p-base text-ink-gray-7">{{ part.about }}</p>
			<ul class="mt-3 space-y-3">
				<li v-for="(family, index) in part.shown" :key="index">
					<FamilyCard :family="family" />
				</li>
			</ul>
			<Button
				v-if="part.rest"
				size="lg"
				class="mt-3 min-h-12 w-full"
				:label="__('Show {0} More', [part.rest])"
				@click="open.add(part.kind)"
			/>
		</section>

		<h2 class="mt-7 text-xl-semibold text-ink-gray-9">{{ __("What the families read") }}</h2>
		<MessageText class="mt-3" :subject="data.subject" :message="data.message" />
	</LoadState>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, reactive, ref } from "vue";

import { getErrorText, post, useRead } from "@/api";
import LoadState from "@/components/LoadState.vue";
import { formatMoment } from "@/dates";
import { __ } from "@/translate";

import { useFresh } from "../useFresh";
import FamilyCard from "./FamilyCard.vue";
import { countFamilies, describeWays, type FamilyToCall, type Result } from "./message";
import MessageText from "./MessageText.vue";

const props = defineProps<{ message: string }>();

const result = useRead<Result>("campit.urgent.get_result", () => ({ message: props.message }));
const data = computed(() => result.data!);
/** How often the page asks again while emails leave, in ms. */
const WHILE_SENDING = 3_000;
useFresh(() => result.data?.is_on_its_way && result.reload(), WHILE_SENDING);
useFresh(() => result.reload());

const state = computed(() => {
	const { families, nobody, is_on_its_way, gone, all } = data.value;
	if (is_on_its_way)
		return {
			title: __("On its way: {0} of {1} emails and texts have left", [gone, all]),
			icon: "lucide-send",
			ink: "text-ink-gray-9",
		};
	return nobody
		? {
				title: __("It reached {0} of {1} families", [families - nobody, families]),
				icon: "lucide-triangle-alert",
				ink: "text-ink-red-8",
		  }
		: {
				title: __("It reached every family"),
				icon: "lucide-circle-check",
				ink: "text-ink-green-8",
		  };
});

/** With more families than this, those who have at least an email or a text start short. */
const SHOWN = 5;
const open = reactive(new Set<string>());

const PARTS: {
	kind: FamilyToCall["reached_by"];
	getTitle: (count: string) => string;
	about: string;
}[] = [
	{
		kind: "nobody",
		getTitle: (count) => __("Call {0} now", [count]),
		about: __("Nobody got the message for these campers."),
	},
	{
		kind: "not_everyone",
		getTitle: (count) => __("One adult got nothing: {0}", [count]),
		about: __("Another adult of the family got it."),
	},
	{
		kind: "email",
		getTitle: (count) => __("Only by email: {0}", [count]),
		about: __("An email can wait unread. Call them when they must know it now."),
	},
	{
		kind: "text",
		getTitle: (count) => __("Only by text: {0}", [count]),
		about: __("The camp has no email address for them, or the email did not go out."),
	},
];

const parts = computed(() =>
	PARTS.map(({ kind, getTitle, about }) => {
		const families = data.value.to_call.filter((family) => family.reached_by === kind);
		const shown = kind === "nobody" || open.has(kind) ? families : families.slice(0, SHOWN);
		const rest = families.length - shown.length;
		return { kind, title: getTitle(countFamilies(families.length)), about, shown, rest };
	}).filter((part) => part.shown.length)
);

const problem = ref("");
const isSending = ref(false);

async function sendAgain() {
	problem.value = "";
	isSending.value = true;
	try {
		await post("campit.urgent.send_again", { message: props.message });
		await result.reload();
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSending.value = false;
}
</script>
