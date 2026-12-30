<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The address and the phone that the camp has. A family that moved has no other moment to notice. -->
	<section v-if="family.data">
		<h2 class="mb-3 text-xl-semibold text-ink-gray-9">{{ __("How the camp reaches you") }}</h2>
		<dl class="divide-y divide-outline-gray-2 border-y border-outline-gray-2">
			<div
				v-for="row in rows"
				:key="row.label"
				class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-0.5 py-3"
			>
				<dt class="text-base text-ink-gray-6">{{ row.label }}</dt>
				<dd class="col-start-1 break-words text-lg text-ink-gray-9">
					<bdi>{{ row.text }}</bdi>
				</dd>
				<dd v-if="row.change" class="col-start-2 row-span-2 row-start-1 self-center">
					<button
						type="button"
						class="min-h-11 text-base-medium text-ink-gray-7 underline underline-offset-4"
						:aria-label="__('Change: {0}', [row.label])"
						@click="row.change"
					>
						{{ __("Change") }}
					</button>
				</dd>
			</div>
		</dl>
		<HouseholdSheet
			v-model:open="isHouseholdOpen"
			:family="family.data"
			@saved="family.reload()"
		/>
		<PersonSheet
			v-if="you"
			v-model:open="isPersonOpen"
			:person="you"
			:grades="family.data.grades"
			is-adult
			@saved="family.reload()"
		/>
	</section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";

import { useRead } from "@/api";
import { __ } from "@/translate";

import HouseholdSheet from "../family/HouseholdSheet.vue";
import PersonSheet from "../family/PersonSheet.vue";
import { getAddress, type Family } from "../family/types";

const family = useRead<Family>("campit.family.get_family");
const isHouseholdOpen = ref(false);
const isPersonOpen = ref(false);

const you = computed(() => family.data!.adults.find((adult) => adult.is_you));
const rows = computed(() => {
	const { household, can_edit } = family.data!;
	const address = getAddress(household).join(", ");
	const phone = {
		label: __("Mobile phone"),
		text: you.value?.primary_phone || __("The camp has none"),
		change: () => (isPersonOpen.value = true),
	};
	const home = {
		label: __("Address"),
		text: address || __("The camp has none"),
		change: can_edit ? () => (isHouseholdOpen.value = true) : undefined,
	};
	// The camp may hide the address from someone who can't change it.
	return [...(address || can_edit ? [home] : []), ...(you.value ? [phone] : [])];
});
</script>
