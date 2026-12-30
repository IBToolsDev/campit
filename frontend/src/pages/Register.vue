<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Register: Who, Sessions, the questions of each person, Review and Done. One address for each step, so that
	     the phone's Back works, and one read for all of them. -->
	<PlacedOrder v-if="step === 'done' && order" :key="order" :order-key="order" />
	<LoadState v-else :resource="register">
		<PageBody v-if="!register.data!.sessions.length" :title="__('Register')">
			<EmptyState
				drawing="tent"
				:title="__('No camp week is open for registration yet')"
				:body="
					register.data!.notice ||
					__('When the camp opens a week, you can sign up your campers here.')
				"
			/>
		</PageBody>
		<component
			:is="STEPS[step]"
			v-else-if="isReady && !isLost"
			:key="here"
			:register="register.data!"
			:person="person"
			:step="path.indexOf(here) + 1"
			:steps="steps"
			:back="path[path.indexOf(here) - 1]"
			:next="path[path.indexOf(here) + 1]"
			:reload="register.reload"
		/>
	</LoadState>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useRead } from "@/api";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { isPaid } from "@/money";
import {
	cart,
	emptyCart,
	getPeopleWithQuestions,
	isAnswered,
	openCart,
	startAgain,
} from "./register/cart";
import Done from "./register/Done.vue";
import PlacedOrder from "./register/PlacedOrder.vue";
import Questions from "./register/Questions.vue";
import Review from "./register/Review.vue";
import Sessions from "./register/Sessions.vue";
import type { Register } from "./register/types";
import Who from "./register/Who.vue";

const STEPS = { who: Who, sessions: Sessions, questions: Questions, review: Review, done: Done };

const route = useRoute();
const router = useRouter();

const step = computed(() => (route.params.step || "who") as keyof typeof STEPS);
const person = computed(() => route.params.person as string);
const here = computed(() =>
	["/register", route.params.step, person.value].filter(Boolean).join("/")
);

/** When families pay for camp, Done has the key of its order in the address: the card page leads back to it. */
const order = computed(() => (isPaid && (route.query.order as string)) || null);

// The camp week that the family came for, the code of a group, and Register Again.
const { session, join, again } = route.query as Record<string, string | undefined>;
if (join) cart.join_code = join;
const isReady = ref(false);
const register = useRead<Register>("campit.register.get_register", () => ({
	session,
	join_code: cart.join_code,
	again: cart.again || (again && !isReady.value) ? "1" : undefined,
}));

watch(
	() => register.data,
	(data) => {
		if (!data) return;
		openCart(data);
		if (!isReady.value && (session || join || again)) {
			cart.wanted = session || cart.wanted;
			if (again) startAgain(data);
			// The cart knows them now, and Back leads to an address without them.
			router.replace(here.value);
		}
		// A group can close while the family registers.
		cart.join_code = data.group?.join_code || null;
		cart.wanted = data.group?.session || cart.wanted;
		isReady.value = true;
	}
);

/** The addresses of the steps that this family goes through. Register Again begins with the camp weeks, and leaves out
 * the questions of someone about whom nothing is open. Review has a way to them. */
const path = computed(() => [
	...(cart.again ? [] : ["/register"]),
	"/register/sessions",
	...getPeopleWithQuestions(register.data!)
		.filter(
			(name) =>
				!isAnswered(register.data!, name) ||
				cart.opened.includes(name) ||
				person.value === name
		)
		.map((name) => `/register/questions/${name}`),
	"/register/review",
]);

/** Until the camp weeks are chosen, count one screen of questions for each person. */
const steps = computed(() =>
	!cart.again && ["who", "sessions"].includes(step.value)
		? 3 + (cart.people.length || 1)
		: path.value.length
);

/** A step with nothing to show, such as Review after the order is in, leads to the first one. */
const isLost = computed(() => {
	if (!isReady.value || step.value === "who") return false;
	if (step.value === "done") return !cart.registrations && !order.value;
	if (step.value === "sessions") return !cart.people.length;
	return !cart.lines.length || !path.value.includes(here.value);
});
watch(isLost, (isNow) => isNow && router.replace("/register"));

// What Done showed is over, and the next registration starts anew.
watch(step, (_now, before) => {
	if (before !== "done") return;
	emptyCart();
	register.reload();
});
onBeforeUnmount(() => cart.registrations && emptyCart());
</script>
