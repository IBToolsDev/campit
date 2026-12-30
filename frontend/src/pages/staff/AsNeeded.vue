<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who has a medicine that belongs to no pass, and the way to give anyone at camp something. -->
	<PageBody :title="__('As Needed')">
		<template #top><BackLink to="/staff/med-pass" /></template>
		<LoadState :resource="read">
			<CamperPicker
				v-if="read.data!.campers.length"
				class="mt-4"
				:campers="campers"
				@pick="open"
			/>
			<EmptyState
				v-else
				drawing="first-aid"
				:title="__('Nobody is at camp yet')"
				:body="__('The campers show here as soon as the gate has checked them in.')"
			/>
		</LoadState>
		<AppSheet v-model:open="isOpen" :title="__('Give a Medicine')">
			<GiveForm :person="person" @given="isOpen = false" />
		</AppSheet>
	</PageBody>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";

import { useRead } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import BackLink from "@/components/BackLink.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { __ } from "@/translate";

import CamperPicker from "./nurse/CamperPicker.vue";
import GiveForm from "./nurse/GiveForm.vue";

const read = useRead<{
	campers: {
		person: string;
		name: string;
		cabin: string | null;
		medicines: { medication_name: string; self_carry: number }[];
	}[];
}>("campit.cmp_health.as_needed.get_as_needed");

const campers = computed(() =>
	read.data!.campers.map(({ medicines, ...camper }) => ({
		...camper,
		lines: medicines.map(({ medication_name, self_carry }) =>
			self_carry ? __("{0}, carried by the camper", [medication_name]) : medication_name
		),
	}))
);

const isOpen = ref(false);
const person = ref("");
function open(chosen: string) {
	person.value = chosen;
	isOpen.value = true;
}
</script>
