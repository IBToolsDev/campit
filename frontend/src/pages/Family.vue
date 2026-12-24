<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody :title="__('Family')">
		<LoadState :resource="family">
			<div v-if="family.data" class="mt-6 space-y-10">
				<section :aria-label="__('Household')">
					<div class="flex items-start justify-between gap-3">
						<div class="min-w-0">
							<h2 class="break-words text-xl-semibold text-ink-gray-9">
								{{ family.data.household.family_name || __("Your household") }}
							</h2>
							<p
								v-for="line in address"
								:key="line"
								class="break-words text-p-lg text-ink-gray-7"
							>
								{{ line }}
							</p>
							<p v-if="!address.length" class="text-p-lg text-ink-gray-6">
								{{ __("The camp has no address of you yet.") }}
							</p>
							<p
								v-if="family.data.household.home_church_name"
								class="mt-1 text-p-lg text-ink-gray-7"
							>
								{{
									__("Home church: {0}", [
										family.data.household.home_church_name,
									])
								}}
							</p>
						</div>
						<Button
							v-if="family.data.can_edit"
							size="lg"
							class="min-h-11 shrink-0"
							:label="__('Edit')"
							@click="isHouseholdOpen = true"
						/>
					</div>
				</section>

				<section v-for="group in groups" :key="group.title" :aria-label="group.title">
					<h2 class="mb-3 text-xl-semibold text-ink-gray-9">{{ group.title }}</h2>
					<ul
						v-if="group.people.length"
						class="mb-3 divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
					>
						<li v-for="person in group.people" :key="person.name">
							<PersonRow
								:person="person"
								:lines="group.describe(person)"
								v-on="
									person.can_edit
										? { click: () => open(group.isAdult, person) }
										: {}
								"
							/>
						</li>
					</ul>
					<p v-else class="mb-3 text-p-lg text-ink-gray-6">{{ __("Nobody yet.") }}</p>
					<Button
						v-if="family.data.can_edit"
						size="lg"
						class="min-h-11"
						icon-left="lucide-plus"
						:label="group.add"
						@click="open(group.isAdult)"
					/>
				</section>

				<PickupSection
					v-if="family.data.pickup"
					:pickup="family.data.pickup"
					:children="family.data.children"
					:phone="family.data.contact.phone"
					@changed="family.reload()"
				/>

				<PhotoQuestions
					v-if="!family.data.needs_guardian"
					:children="family.data.children"
				/>

				<section :aria-label="__('Messages from the camp')">
					<h2 class="mb-1 text-xl-semibold text-ink-gray-9">
						{{ __("Messages from the camp") }}
					</h2>
					<p class="mb-3 text-p-lg text-ink-gray-6">
						{{ __("Only for you. Each adult chooses for themselves.") }}
					</p>
					<MessageChoices v-model="family.data.messages" />
				</section>

				<section class="text-p-lg text-ink-gray-7">
					<p>{{ help }}</p>
					<ContactLinks v-bind="family.data.contact" />
				</section>
			</div>
		</LoadState>

		<template v-if="family.data">
			<HouseholdSheet
				v-model:open="isHouseholdOpen"
				:family="family.data"
				@saved="family.reload()"
			/>
			<PersonSheet
				v-model:open="isPersonOpen"
				:grades="family.data.grades"
				:last-name="family.data.adults.find((adult) => adult.is_you)?.last_name"
				:person="chosen.person"
				:is-adult="chosen.isAdult"
				:needs-guardian="family.data.needs_guardian"
				@saved="family.reload()"
			/>
		</template>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, nextTick, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { useRead } from "@/api";
import ContactLinks from "@/components/ContactLinks.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { __ } from "@/translate";

import HouseholdSheet from "./family/HouseholdSheet.vue";
import MessageChoices from "./family/MessageChoices.vue";
import PersonRow from "./family/PersonRow.vue";
import PersonSheet from "./family/PersonSheet.vue";
import PhotoQuestions from "./family/PhotoQuestions.vue";
import PickupSection from "./family/PickupSection.vue";
import type { Adult, Family, Person } from "./family/types";

const family = useRead<Family>("campit.family.get_family");

const isHouseholdOpen = ref(false);
const isPersonOpen = ref(false);
const chosen = ref<{ isAdult: boolean; person?: Person }>({ isAdult: false });

function open(isAdult: boolean, person?: Person) {
	chosen.value = { isAdult, person };
	isPersonOpen.value = true;
}

/** Another page can lead to one part of this one, such as /camp/family#pickup. */
const { hash } = useRoute();
const stopWaiting = watch(
	() => family.data,
	async (data) => {
		if (!data) return;
		await nextTick();
		stopWaiting();
		if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
	},
	{ immediate: true }
);

const address = computed(() => {
	const { address_line1, address_line2, city, state, pincode, country } = family.data!.household;
	const region = [state, pincode].filter(Boolean).join(" ");
	const lines = [address_line1, address_line2, [city, region].filter(Boolean).join(", ")];
	return [...lines, lines.some(Boolean) && country && __(country)].filter(Boolean) as string[];
});

const groups = computed(() => [
	{
		title: __("Children"),
		add: __("Add a child"),
		isAdult: false,
		people: family.data!.children,
		describe: describeChild,
	},
	{
		title: __("Adults"),
		add: __("Add an adult"),
		isAdult: true,
		people: family.data!.adults,
		describe: (person: Person) => describeAdult(person as Adult),
	},
]);

function describeChild({ grade, age }: Person): string[] {
	if (grade && age) return [__("{0}, age {1}", [__(grade), age])];
	return [grade ? __(grade) : age != null && __("Age {0}", [age])].filter(Boolean) as string[];
}

function describeAdult(adult: Adult): string[] {
	const role = adult.is_guardian
		? __("Looks after the children")
		: __("Changes only their own details");
	const account =
		adult.has_account === false &&
		(adult.primary_email
			? __("No account yet. {0} can make one with {1}.", [
					adult.first_name,
					adult.primary_email,
			  ])
			: __("No account"));
	return [role, adult.primary_phone, account].filter(Boolean) as string[];
}

const help = computed(() =>
	family.data!.can_edit
		? __(
				"To take someone off your household, or to change an email address, please ask the camp."
		  )
		: __(
				"A parent or guardian changes the children and the address. If you should be one, please ask the camp."
		  )
);
</script>
