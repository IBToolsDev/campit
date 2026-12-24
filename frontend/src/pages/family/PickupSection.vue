<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who else may collect the children. The guardian confirms the list once for each season. -->
	<section id="pickup" class="scroll-mt-4" :aria-label="__('Pickup list')">
		<h2 class="mb-1 text-xl-semibold text-ink-gray-9">{{ __("Pickup list") }}</h2>
		<p class="mb-3 text-p-lg text-ink-gray-6">
			{{ always }} {{ __("Add everyone else who may take a child home.") }}
		</p>
		<ul
			v-if="pickup.people.length"
			class="mb-3 divide-y divide-outline-gray-2 overflow-hidden rounded-6 border border-outline-gray-2"
		>
			<li v-for="person in pickup.people" :key="person.name">
				<PersonRow
					:person="getRow(person)"
					:lines="describe(person)"
					@click="open(person)"
				/>
			</li>
		</ul>
		<Button
			size="lg"
			class="min-h-11"
			icon-left="lucide-plus"
			:label="__('Add someone')"
			@click="open()"
		/>

		<div class="mt-6">
			<StatusText
				v-if="pickup.is_confirmed && !isChanged"
				:label="__('You confirmed this list: {0}', [formatDay(pickup.confirmed_on!)])"
				icon="lucide-circle-check"
				ink="text-ink-green-8"
			/>
			<Button
				v-else
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="__('These adults may collect my child.')"
				@click="confirm"
			/>
			<p v-if="problem" role="alert" class="mt-2 text-base text-ink-red-7">{{ problem }}</p>
		</div>

		<p class="mt-4 text-p-lg text-ink-gray-7">
			{{ __("Is there someone who must not collect your child? Call the camp office.") }}
		</p>
		<ContactLinks :phone="phone" :email="null" />

		<PickupSheet
			v-model:open="isOpen"
			:person="chosen"
			:children="children"
			:relationships="pickup.relationships"
			@saved="change"
		/>
	</section>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText, useChange } from "@/api";
import ContactLinks from "@/components/ContactLinks.vue";
import StatusText from "@/components/StatusText.vue";
import { formatDay, getToday } from "@/dates";
import { __ } from "@/translate";

import PersonRow from "./PersonRow.vue";
import PickupSheet from "./PickupSheet.vue";
import type { Person, Pickup, PickupList } from "./types";

const props = defineProps<{ pickup: PickupList; children: Person[]; phone: string | null }>();
const emit = defineEmits<{ changed: [] }>();

const isOpen = ref(false);
const chosen = ref<Pickup>();
/** After a change the button comes back, for the list as it is now. */
const isChanged = ref(false);
const isSaving = ref(false);
const problem = ref("");

const always = computed(() => {
	const names = new Intl.ListFormat(document.documentElement.lang).format(props.pickup.always);
	return props.pickup.always.length > 1
		? __("{0} may always collect the children.", [names])
		: __("{0} may always collect your child.", [names]);
});

function getRow({ name, person_name, photo }: Pickup): Person {
	return {
		name,
		full_name: person_name,
		first_name: person_name,
		photo,
		is_you: false,
		can_edit: true,
	};
}

function describe({ relationship, phone, camper, valid_until }: Pickup): string[] {
	const child = props.children.find((one) => one.name === camper);
	return [
		relationship && __(relationship),
		phone,
		child && __("Only for {0}", [child.first_name]),
		valid_until &&
			(valid_until < getToday()
				? __("Ended: {0}", [formatDay(valid_until)])
				: __("Until {0}", [formatDay(valid_until)])),
	].filter(Boolean) as string[];
}

function open(person?: Pickup) {
	chosen.value = person;
	isOpen.value = true;
}

function change() {
	isChanged.value = true;
	problem.value = "";
	emit("changed");
}

const { submit } = useChange<string, { people: string[] }>(
	"campit.pickup_list.confirm_pickup_list"
);

async function confirm() {
	isSaving.value = true;
	problem.value = "";
	try {
		await submit({ people: props.pickup.people.map((person) => person.name) });
		isChanged.value = false;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	// Also after a refusal, because another parent can have changed the list.
	emit("changed");
	isSaving.value = false;
}
</script>
