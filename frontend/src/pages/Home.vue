<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody :title="__('Welcome, {0}', [boot.user.first_name])">
		<LoadState :resource="home">
			<EmptyState
				v-if="!home.data!.cards.length"
				drawing="backpack"
				:title="__('Who is going to camp?')"
				:body="
					__(
						'Nobody is signed up now. After you sign up a camper, their week of camp shows here.'
					)
				"
			>
				<Button
					variant="solid"
					size="lg"
					class="main-action min-h-11 px-5"
					route="/register"
					:label="__('See which weeks are open')"
				/>
			</EmptyState>
			<template v-else>
				<ul class="mt-5 space-y-4">
					<li v-for="card in home.data!.cards" :key="card.registration">
						<CampCard :card="card" @cancel="ask(card)" />
					</li>
				</ul>
				<Button
					v-if="home.data!.can_register"
					size="lg"
					variant="solid"
					class="main-action mt-6 min-h-12 w-full"
					route="/register"
					:label="__('Register for a camp week')"
				/>
			</template>
			<!-- For someone who came to serve and made an account first, which leads to this page. -->
			<RouterLink
				v-if="boot.takes_applications && !boot.has_staff_page"
				to="/serve"
				class="mt-6 inline-flex min-h-11 items-center self-center text-base-medium text-ink-gray-7 underline underline-offset-4"
			>
				{{ __("Would you like to serve at camp?") }}
			</RouterLink>
		</LoadState>
	</PageBody>
	<CancelSheet
		v-if="leaving"
		v-model:open="isAsking"
		:card="leaving"
		:reasons="home.data!.cancel_reasons"
		@cancelled="home.reload()"
	/>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { ref } from "vue";

import { useRead } from "@/api";
import { boot } from "@/boot";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";

import CampCard from "./home/CampCard.vue";
import CancelSheet from "./home/CancelSheet.vue";
import type { Card, Home } from "./home/types";

const home = useRead<Home>("campit.home.get_home");

/** The card that the family is about to cancel. It stays while the sheet closes. */
const leaving = ref<Card>();
const isAsking = ref(false);

function ask(card: Card) {
	leaving.value = card;
	isAsking.value = true;
}
</script>
