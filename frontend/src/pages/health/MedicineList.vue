<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The medicines that someone brings to camp. Each one goes to the camp as soon as it is added. -->
	<div>
		<ul
			v-if="medicines.length"
			class="mb-3 divide-y divide-outline-gray-2 overflow-hidden rounded-5 border border-outline-gray-3"
			:aria-label="__('Medicines')"
		>
			<li v-for="medicine in medicines" :key="medicine.medication">
				<component
					:is="medicine.can_edit ? 'button' : 'div'"
					:type="medicine.can_edit ? 'button' : undefined"
					class="medicine flex min-h-14 w-full items-center gap-3 px-4 py-3 text-start text-base text-ink-gray-7"
					@click="medicine.can_edit && open(medicine)"
				>
					<span class="min-w-0 flex-1 break-words">
						<span class="block text-lg-medium text-ink-gray-9">{{
							[medicine.medication_name, medicine.dose].filter(Boolean).join(", ")
						}}</span>
						<span class="block">{{ describe(medicine) }}</span>
						<span
							v-if="getAnswer(medicine)"
							class="block font-medium text-ink-gray-8"
							>{{ getAnswer(medicine) }}</span
						>
					</span>
					<span
						v-if="medicine.can_edit"
						class="lucide-chevron-right size-5 shrink-0 text-ink-gray-6 rtl:-scale-x-100"
						aria-hidden="true"
					/>
				</component>
				<!-- What the family answers about this medicine. -->
				<slot :medicine="medicine" />
			</li>
		</ul>
		<Button
			size="lg"
			class="min-h-11"
			icon-left="lucide-plus"
			:label="__('Add a medicine')"
			@click="open()"
		/>
		<MedicineSheet
			v-model:open="isOpen"
			:medicine="chosen"
			:names="names"
			:save="(values) => save(chosen?.medication || null, values)"
			:remove="() => remove(chosen!.medication)"
		/>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import { formatTime } from "@/dates";
import { __ } from "@/translate";

import MedicineSheet from "./MedicineSheet.vue";
import type { Medicine } from "./types";

const props = defineProps<{
	medicines: Medicine[];
	/** What the family typed before. */
	names: string[];
	save: (medication: string | null, values: Record<string, unknown>) => Promise<unknown>;
	remove: (medication: string) => Promise<unknown>;
}>();

const isOpen = ref(false);
const chosenName = ref<string>();
/** As the camp has it now, also while the sheet is open. */
const chosen = computed(() =>
	props.medicines.find(({ medication }) => medication === chosenName.value)
);

function open(medicine?: Medicine) {
	chosenName.value = medicine?.medication;
	isOpen.value = true;
}

/** What the nurse decided for a camp week that is not over. A medicine that went home again is as before. */
function getAnswer({ camp_status, camp_week }: Medicine): string | undefined {
	if (camp_status === "Accepted")
		return __("The camp has this medicine for {0}. Please call the camp to change it.", [
			camp_week!,
		]);
	if (camp_status === "Refused")
		return __("The nurse did not take it for {0}. Please call the camp.", [camp_week!]);
	if (camp_status === "Stopped")
		return __("The nurse stopped it for {0}. Please call the camp.", [camp_week!]);
}

const describe = (medicine: Medicine) =>
	[
		medicine.at_breakfast && __("At breakfast"),
		medicine.at_lunch && __("At lunch"),
		medicine.at_dinner && __("At dinner"),
		medicine.at_bedtime && __("At bedtime"),
		medicine.other_time && __("At {0}", [formatTime(medicine.other_time)]),
		medicine.is_prn && __("Only when needed"),
	]
		.filter(Boolean)
		.join(" · ");
</script>

<style>
/* The list would cut the ring off. */
.medicine:focus-visible {
	outline-offset: -2px;
}
</style>
