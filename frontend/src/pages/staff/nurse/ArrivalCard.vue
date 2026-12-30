<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- One camper at the table of the nurse: what the family wrote down and waits for her, and what the camp has. -->
	<article class="mt-3 rounded-6 border border-outline-gray-3 p-4" :aria-label="camper.name">
		<CamperHead :camper="camper" :note="card.cabin">
			<p v-if="!card.is_here" class="text-p-base text-ink-gray-7">
				{{ card.has_left ? __("Has left") : __("Not here yet") }}
			</p>
		</CamperHead>
		<p v-if="card.see_nurse" class="mt-3 flex gap-2 text-p-base text-ink-amber-8">
			<span class="lucide-message-circle-question mt-1 size-4 shrink-0" aria-hidden="true" />
			{{ __("You have a question about the health form of this camper.") }}
		</p>

		<div
			v-if="card.to_take_over.length || card.changed.length"
			class="mt-3 rounded-5 bg-surface-gray-2 p-3"
		>
			<p v-if="card.to_take_over.length" class="text-p-base text-ink-gray-8">
				{{
					__("The camp still has these from the camp week before: {0}", [
						listNames(card.to_take_over),
					])
				}}
			</p>
			<p v-if="card.changed.length" class="text-p-base text-ink-amber-8">
				{{
					__(
						"The family changed or removed these since: {0}. Do not go on with the old ones.",
						[listNames(card.changed)]
					)
				}}
			</p>
			<Button
				v-if="card.to_take_over.length"
				variant="solid"
				size="lg"
				class="main-action mt-3 min-h-12 w-full"
				:loading="isSending"
				:label="__('Take Over')"
				@click="takeOver"
			/>
		</div>

		<ul
			v-if="card.to_accept.length || card.decided.length"
			class="mt-3 divide-y divide-outline-gray-2"
			:aria-label="__('Medicines')"
		>
			<li v-for="row in card.to_accept" :key="row.medication" class="py-3 last:pb-0">
				<MedicineLabel :medicine="row">
					<p>{{ getTimes(row) }}</p>
					<p v-if="row.prn_instructions">{{ row.prn_instructions }}</p>
				</MedicineLabel>
				<div class="mt-3 grid grid-cols-2 gap-3">
					<Button
						:variant="card.to_take_over.length ? 'subtle' : 'solid'"
						size="lg"
						class="min-h-12"
						:class="{ 'main-action': !card.to_take_over.length }"
						:label="__('Accept')"
						@click="open(row)"
					/>
					<Button
						size="lg"
						class="min-h-12"
						:label="__('Refuse')"
						@click="refuse(row)"
					/>
				</div>
			</li>
			<li v-for="copy in card.decided" :key="copy.medication" class="py-3 last:pb-0">
				<div class="flex items-start gap-2">
					<MedicineLabel :medicine="copy" class="flex-1">
						<p>{{ getTimes(copy) }}</p>
						<p v-if="copy.prn_instructions">{{ copy.prn_instructions }}</p>
						<p v-if="copy.count_left !== null">
							{{
								copy.count_left
									? __("Left: {0}", [copy.count_left])
									: __("None left")
							}}
						</p>
						<p v-if="copy.first_dose_on">
							{{ __("First dose: {0}", [formatMoment(copy.first_dose_on)]) }}
						</p>
						<StatusText class="mt-1" v-bind="LOOKS[copy.status]" />
						<p v-if="copy.why">{{ copy.why }}</p>
					</MedicineLabel>
					<MedicineMenu
						v-if="['Accepted', 'Stopped'].includes(copy.status)"
						:medication="copy.medication"
						:name="copy.medication_name"
						:count-left="copy.count_left"
						:count-per-dose="copy.count_per_dose"
						:is-stopped="copy.status === 'Stopped'"
						@changed="emit('changed')"
					/>
				</div>
				<Button
					v-if="copy.row && !(card.has_left && copy.status === 'Returned')"
					size="lg"
					class="mt-3 min-h-11"
					:label="
						copy.status === 'Refused' ? __('Accept After All') : __('Accept Again')
					"
					@click="open(copy.row)"
				/>
			</li>
		</ul>

		<p v-if="problem" role="alert" class="mt-3 text-base text-ink-red-7">{{ problem }}</p>
		<div class="mt-3 flex flex-wrap gap-2">
			<Button
				v-if="kept.length && (isLeaving || card.has_left)"
				size="lg"
				class="min-h-11"
				icon-left="lucide-package-check"
				:loading="isSaving"
				:label="__('Everything Went Home')"
				@click="giveAllBack"
			/>
			<Button
				v-if="!card.has_left"
				size="lg"
				class="min-h-11"
				icon-left="lucide-plus"
				:label="__('Add a Medicine')"
				@click="isAdding = true"
			/>
		</div>

		<MedicineSheet
			v-model:open="isAdding"
			:names="names"
			:save="async (values) => openNew(values)"
			:remove="async () => {}"
		/>
		<AppSheet v-model:open="isAccepting" :title="__('Accept')">
			<AcceptForm
				:medicine="medicine!"
				:times="getTimes(medicine!)"
				:first-doses="medicine!.first_doses"
				:has-hours="card.has_hours"
				:accept="accept"
				:is-sending="isSending"
				@back="isAccepting = false"
			/>
		</AppSheet>
		<AskSheet :asked="asked" />
	</article>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText, post, useKey } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import StatusText from "@/components/StatusText.vue";
import { formatMoment } from "@/dates";
import MedicineSheet from "@/pages/health/MedicineSheet.vue";
import { __ } from "@/translate";

import AcceptForm from "./AcceptForm.vue";
import AskSheet from "./AskSheet.vue";
import CamperHead from "./CamperHead.vue";
import MedicineLabel from "./MedicineLabel.vue";
import MedicineMenu from "./MedicineMenu.vue";
import {
	getTimes,
	isKept,
	listNames,
	type Camper,
	type Card,
	type Copy,
	type Row,
	type Written,
} from "./nurse";
import { useAsk } from "./useAsk";

const props = defineProps<{
	card: Card;
	camper: Camper;
	/** Whether the camp week ends today. */
	isLeaving: boolean;
	/** The names of medicines at this camp, to choose from. */
	names: string[];
}>();
const emit = defineEmits<{ changed: [] }>();

const LOOKS: Record<Copy["status"], { label: string; icon: string; ink: string }> = {
	Accepted: { label: __("Accepted"), icon: "lucide-circle-check", ink: "text-ink-green-8" },
	Refused: { label: __("Refused"), icon: "lucide-circle-slash", ink: "text-ink-red-8" },
	Stopped: { label: __("Stopped"), icon: "lucide-octagon-x", ink: "text-ink-amber-8" },
	Returned: { label: __("Returned"), icon: "lucide-package-check", ink: "text-ink-gray-7" },
};

const { asked, isSending, ask, send } = useAsk();
const isSaving = ref(false);
const problem = ref("");
const kept = computed(() => props.card.decided.filter(isKept));

async function change(method: string, values: Record<string, unknown>) {
	isSaving.value = true;
	problem.value = "";
	try {
		await post(`campit.cmp_health.medicines.${method}`, values);
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
	// Also after a refusal, because then the camp has something else than this card.
	emit("changed");
}

/** Before the camper is here, the camp asks for the first dose. */
async function takeOver() {
	problem.value = "";
	try {
		const { registration } = props.card;
		if (!(await send("campit.cmp_health.medicines.take_over", { registration }))) return;
	} catch (error) {
		problem.value = getErrorText(error);
	}
	emit("changed");
}

async function refuse({ medication, medication_name, modified }: Row) {
	const reason = await ask({
		kind: "text",
		title: __("Refuse {0}", [medication_name]),
		label: __("Why does the camp not take it?"),
		action: __("Refuse"),
	});
	const { registration } = props.card;
	if (reason) await change("refuse_medicine", { registration, medication, reason, modified });
}

async function giveAllBack() {
	if (props.card.is_here) {
		const answer = await ask({
			kind: "yes",
			title: __("Everything Went Home"),
			text: __("{0} is still at camp, and gets no more doses after this.", [
				props.camper.name,
			]),
			action: __("Everything Went Home"),
		});
		if (answer === undefined) return;
	}
	for (const { medication } of kept.value) {
		await change("give_back", { medication });
		if (problem.value) return;
	}
}

/** The medicine that the nurse accepts: of the family, or one that she found in the bag and typed. */
const medicine = ref<Written & Partial<Row> & Pick<Row, "first_doses">>();
const isAccepting = ref(false);
const isAdding = ref(false);
const getKey = useKey();

function open(row: Row) {
	medicine.value = row;
	isAccepting.value = true;
}

/** The camp says which passes there are as soon as the nurse sends it. */
function openNew(values: Record<string, unknown>) {
	medicine.value = { ...(values as unknown as Written), first_doses: [] };
	isAccepting.value = true;
}

async function accept(answers: Record<string, unknown>) {
	const { registration } = props.card;
	const { medication, modified, first_doses, ...values } = medicine.value!;
	const change = { registration, ...answers };
	const done = medication
		? await send("campit.cmp_health.medicines.accept", { ...change, medication, modified })
		: await send("campit.cmp_health.medicines.add_medicine", {
				...change,
				values,
				send_key: getKey(values),
		  });
	if (!done) return;
	isAccepting.value = false;
	emit("changed");
}
</script>
