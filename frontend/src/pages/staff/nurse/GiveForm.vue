<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Give a camper something that belongs to no pass: a medicine of their own, or one of the camp. What they had in
	     the last 24 hours stands above the choice, whatever it is called. -->
	<LoadState :resource="camper">
		<form ref="form" class="space-y-5" novalidate @submit.prevent="give">
			<CamperHead :camper="camper.data!" heading="h2">
				<p v-if="!camper.data!.is_here" class="text-p-base text-ink-amber-8">
					{{ __("Not at camp now") }}
				</p>
			</CamperHead>

			<section :aria-labelledby="`${id}-given`">
				<h3 :id="`${id}-given`" class="text-base-semibold text-ink-gray-9">
					{{ __("In the last 24 hours") }}
				</h3>
				<ul v-if="camper.data!.given.length" class="divide-y divide-outline-gray-2">
					<li
						v-for="dose in camper.data!.given"
						:key="dose.dose"
						class="flex items-center gap-3 py-2 text-p-base text-ink-gray-7"
					>
						<span class="min-w-0 flex-1 break-words">
							<component
								:is="dose.status === 'Given' ? 'span' : 's'"
								class="block text-base-medium text-ink-gray-9"
							>
								{{
									[dose.medication_name, dose.amount].filter(Boolean).join(", ")
								}}
							</component>
							{{
								[
									dose.status !== "Given" && __(dose.status),
									formatMoment(dose.given_on ?? dose.recorded_on),
									dose.by,
									dose.why,
								]
									.filter(Boolean)
									.join(" · ")
							}}
						</span>
						<Button
							size="lg"
							class="min-h-11 shrink-0"
							:label="__('Correct')"
							@click="correct(dose)"
						/>
					</li>
				</ul>
				<p v-else class="text-p-base text-ink-gray-7">{{ __("No medicine") }}</p>
			</section>

			<div
				v-if="refusal"
				class="rounded-5 bg-surface-amber-2 px-4 py-3 text-p-base text-ink-amber-8"
			>
				{{ refusal }}
			</div>
			<PhoneList
				v-if="refusal && camper.data!.orders.length"
				:phones="camper.data!.phones"
			/>

			<ChoiceField
				v-if="choices.length"
				v-model="chosen"
				required
				:label="__('What do you give?')"
				:choices="choices"
				:error="errors.chosen"
			/>
			<template v-if="choices.length">
				<template v-if="needsCall">
					<p class="text-p-lg text-ink-gray-8">
						{{ __("The family wants a call before the camp gives this.") }}
					</p>
					<PhoneList :phones="camper.data!.phones" />
					<Checkbox
						v-model="values.parent_called"
						padded
						size="md"
						class="min-h-11 w-full justify-center !px-0"
						:label="__('I called a parent')"
					/>
				</template>
				<Textarea
					v-if="needsCall || isMore"
					v-model="values.notes"
					class="w-full"
					:required="needsCall"
					:label="needsCall ? __('What did they say?') : __('Notes')"
					:error="errors.notes"
				/>
				<Textarea
					v-model="values.reason"
					class="w-full"
					required
					:label="__('What does the camper need it for?')"
					:error="errors.reason"
				/>
				<template v-if="isMore">
					<TextInput
						v-model="values.dose_given"
						maxlength="140"
						autocomplete="off"
						:label="__('Another amount')"
						:description="__('Only when you give another amount than the one above.')"
					/>
					<TextInput
						v-model="values.given_on"
						type="datetime-local"
						:label="__('When?')"
						:description="__('Leave it empty when you give it now.')"
					/>
				</template>
				<Button
					v-else
					size="lg"
					class="min-h-11"
					icon-left="lucide-chevron-down"
					:label="__('More')"
					@click="isMore = true"
				/>
				<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
				<Button
					type="submit"
					variant="solid"
					size="lg"
					class="main-action min-h-12 w-full"
					:loading="isSending"
					:label="__('Given')"
				/>
			</template>
		</form>
		<DoseSheet
			v-model:open="isCorrecting"
			:about="about"
			:recorded="wrong"
			@saved="camper.reload()"
		/>
		<AskSheet :asked="asked" />
	</LoadState>
</template>

<script setup lang="ts">
import { Button, Checkbox, Textarea, TextInput, toast } from "frappe-ui";
import { computed, reactive, ref, useId, useTemplateRef } from "vue";

import { getErrorText, useKey, useRead } from "@/api";
import ChoiceField from "@/components/ChoiceField.vue";
import LoadState from "@/components/LoadState.vue";
import { formatMoment, fromField } from "@/dates";
import { showError } from "@/forms/showError";
import { __ } from "@/translate";

import AskSheet from "./AskSheet.vue";
import CamperHead from "./CamperHead.vue";
import DoseSheet from "./DoseSheet.vue";
import type { Answer, Camper, Label, Phone, Recorded, Status } from "./nurse";
import PhoneList from "./PhoneList.vue";
import { useAsk } from "./useAsk";

/** What campit.cmp_health.as_needed.get_camper() answers. */
interface CamperNow extends Camper {
	is_here: boolean;
	/** The answer of the family to medicines of the camp. An adult answers for themselves. */
	permission: "Yes" | "No" | "Call Me First" | "Adult" | null;
	phones: Phone[];
	medicines: (Label & {
		medication: string;
		prn_instructions: string | null;
		self_carry: number;
		count_left: number | null;
	})[];
	orders: (Omit<Label, "instructions"> & {
		standing_order: string;
		max_doses_per_day: number;
	})[];
	given: Given[];
}

interface Given {
	dose: string;
	/** Not "Given" when somebody corrected it since. */
	status: Status;
	medication_name: string;
	amount: string | null;
	given_on: string | null;
	recorded_on: string;
	by: string;
	why: string | null;
}

const props = defineProps<{
	person: string;
	/** The visit to the health center that it belongs to. */
	visit?: string;
}>();
const emit = defineEmits<{ given: [] }>();

const id = useId();
const form = useTemplateRef<HTMLElement>("form");
const camper = useRead<CamperNow>("campit.cmp_health.as_needed.get_camper", {
	person: props.person,
});

/** "own CMED-1" for a medicine from home, or "camp CSO-1" for a standing order. */
const chosen = ref("");
const values = reactive({
	reason: "",
	notes: "",
	parent_called: false,
	dose_given: "",
	given_on: "",
});
const errors = reactive({ chosen: "", reason: "", notes: "" });
const problem = ref("");
/** What is rarely needed shows after a tap. */
const isMore = ref(false);

/** Why the medicines of the camp are not in the choice. */
const refusal = computed(() => {
	const { permission, orders } = camper.data!;
	if (!orders.length)
		return __("The camp has no standing orders, so it has no medicines of its own.");
	if (permission === "No")
		return __("The family does not want the camp to give its own medicines. Call them first.");
	if (!permission)
		return __(
			"The family has not said whether the camp may give its own medicines. Call them first."
		);
	return "";
});
const choices = computed(() => {
	const { medicines, orders } = camper.data!;
	const own = medicines.map((one) => ({
		value: `own ${one.medication}`,
		label: [one.medication_name, one.dose].filter(Boolean).join(", "),
		description: [
			one.self_carry ? __("Carried by the camper") : __("From home"),
			one.prn_instructions,
			one.instructions,
			one.count_left !== null && __("Left: {0}", [one.count_left]),
		]
			.filter(Boolean)
			.join(" · "),
	}));
	const camp = orders.map((one) => ({
		value: `camp ${one.standing_order}`,
		label: [one.medication_name, one.dose].filter(Boolean).join(", "),
		description: [
			__("From the camp"),
			one.reason && __("For: {0}", [one.reason]),
			one.max_doses_per_day && __("At most {0} in 24 hours", [one.max_doses_per_day]),
		]
			.filter(Boolean)
			.join(" · "),
	}));
	return refusal.value ? own : [...own, ...camp];
});
const needsCall = computed(
	() => camper.data!.permission === "Call Me First" && chosen.value.startsWith("camp ")
);

const { asked, isSending, send } = useAsk();
const getKey = useKey();

async function give() {
	errors.chosen = chosen.value ? "" : __("Choose what you give.");
	errors.reason = values.reason.trim() ? "" : __("Write down why.");
	const isCalled = values.parent_called && values.notes.trim();
	errors.notes =
		needsCall.value && !isCalled
			? __("Call a parent first, and write down what they said.")
			: "";
	if (errors.chosen || errors.reason || errors.notes) return showError(form.value);

	const [from, name] = chosen.value.split(" ");
	const change = {
		person: props.person,
		medication: from === "own" ? name : null,
		standing_order: from === "camp" ? name : null,
		health_visit: props.visit ?? null,
		...values,
		parent_called: needsCall.value && values.parent_called,
		given_on: fromField(values.given_on) || null,
	};
	problem.value = "";
	try {
		const answer = await send<Answer>("campit.cmp_health.as_needed.record_as_needed", {
			...change,
			dose_key: getKey(change),
		});
		if (answer) {
			toast.success(__("The dose is written down."));
			emit("given");
		}
	} catch (error) {
		problem.value = getErrorText(error);
	}
}

const isCorrecting = ref(false);
const wrong = ref<Recorded>();
const about = ref("");

function correct({ medication_name, ...recorded }: Given) {
	about.value = [camper.data!.name, medication_name].join(", ");
	wrong.value = {
		...recorded,
		is_corrected: recorded.status !== "Given",
	};
	isCorrecting.value = true;
}
</script>
