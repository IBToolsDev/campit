<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Add someone to the pickup list, change them, or take them off it. -->
	<AppSheet v-model:open="isOpen" :title="person ? person.person_name : __('Add someone')">
		<form class="space-y-5" novalidate @submit.prevent="save">
			<TextInput
				v-model="values.person_name"
				maxlength="80"
				autocomplete="off"
				required
				:label="__('First and last name')"
				:error="errors.person_name"
			/>
			<div class="space-y-1.5">
				<label :for="relationshipId" data-slot="label" class="block">
					{{ __("How do they know your child?") }}
				</label>
				<select
					:id="relationshipId"
					v-model="values.relationship"
					class="min-h-12 w-full rounded-5 border-outline-gray-5 bg-surface-base text-lg text-ink-gray-8"
				>
					<option value="">{{ __("Choose one") }}</option>
					<option v-for="word in relationships" :key="word" :value="word">
						{{ __(word) }}
					</option>
				</select>
			</div>
			<TextInput
				v-model="values.phone"
				type="tel"
				autocomplete="off"
				:label="__('Mobile phone')"
				:error="errors.phone"
			/>
			<PhotoField
				v-model="photo"
				:label="values.person_name || '?'"
				:stored="person?.photo"
			/>
			<ChoiceField
				v-if="children.length > 1"
				v-model="values.camper"
				:label="__('Whom may they collect?')"
				:choices="campers"
			/>
			<TextInput
				v-model="values.valid_until"
				type="date"
				:label="__('Until which day?')"
				:description="__('Leave it empty if there is no last day.')"
				:error="errors.valid_until"
			/>

			<p v-if="problem" role="alert" class="text-base text-ink-red-7">{{ problem }}</p>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="person ? __('Save') : __('Add')"
			/>
			<Button
				v-if="person"
				size="lg"
				variant="ghost"
				theme="red"
				class="min-h-11 w-full"
				:label="isSure ? __('Yes, take them off the list') : __('Take off the list')"
				@click="isSure ? remove() : (isSure = true)"
			/>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Go back')"
				@click="isOpen = false"
			/>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, FrappeResponseError, TextInput, toast } from "frappe-ui";
import { computed, nextTick, reactive, ref, useId, watch } from "vue";

import { getErrorText, useChange } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { getToday } from "@/dates";
import { savePhoto } from "@/photo";
import { __ } from "@/translate";

import PhotoField from "./PhotoField.vue";
import { getChanges, type Person, type Pickup } from "./types";

const props = defineProps<{
	/** Whom to change. Without one, this adds someone. */
	person?: Pickup;
	children: Person[];
	relationships: string[];
}>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [] }>();

const relationshipId = useId();
const values = reactive({
	person_name: "",
	relationship: "",
	phone: "",
	camper: "",
	valid_until: "",
});
const errors = reactive({ person_name: "", phone: "", valid_until: "" });
const photo = ref<Blob | null>();
const problem = ref("");
const isSaving = ref(false);
/** The second tap takes them off. */
const isSure = ref(false);

const campers = computed(() => [
	{ value: "", label: __("All children") },
	...props.children.map((child) => ({
		value: child.name,
		label: __("Only {0}", [child.first_name]),
	})),
]);

watch(isOpen, () => {
	if (!isOpen.value) return;
	for (const field of Object.keys(values) as (keyof typeof values)[])
		values[field] = props.person?.[field] || "";
	photo.value = undefined;
	isSure.value = false;
	clearErrors();
});

function clearErrors() {
	errors.person_name = errors.phone = errors.valid_until = problem.value = "";
}

const { submit: add } = useChange<Pickup, typeof values>("campit.pickup_list.add_pickup");
const { submit: change } = useChange<Pickup, Record<string, string>>(
	"campit.pickup_list.save_pickup"
);
const { submit: takeOff } = useChange<null, { pickup: string }>(
	"campit.pickup_list.remove_pickup"
);
const { submit: removePhoto } = useChange<null, { pickup: string }>(
	"campit.pickup_list.remove_pickup_photo"
);

async function save() {
	clearErrors();
	errors.person_name = values.person_name.trim() ? "" : __("Enter the name.");
	const isOver = values.valid_until && values.valid_until < getToday();
	errors.valid_until =
		isOver && values.valid_until !== props.person?.valid_until
			? __("This day is over already.")
			: "";
	if (errors.person_name || errors.valid_until) return goToError();
	await send(async () => {
		const record = { pickup: await saveValues() };
		if (photo.value)
			await savePhoto("campit.pickup_list.save_pickup_photo", record, photo.value);
		else if (photo.value === null && props.person?.photo) await removePhoto(record);
	});
}

async function saveValues(): Promise<string> {
	if (!props.person) return (await add({ ...values }))!.name;
	const changes = getChanges(values, props.person);
	const pickup = props.person.name;
	if (Object.keys(changes).length) await change({ ...changes, pickup });
	return pickup;
}

const remove = () => send(() => takeOff({ pickup: props.person!.name }));

async function send(work: () => Promise<unknown>) {
	isSaving.value = true;
	try {
		await work();
		toast.success(__("Saved"));
		emit("saved");
		isOpen.value = false;
	} catch (error) {
		explain(error);
	}
	isSaving.value = false;
}

function explain(error: unknown) {
	if (error instanceof FrappeResponseError && error.type === "InvalidPhoneNumberError") {
		errors.phone = __("Enter a phone number with at least 7 digits, such as +1 555 010 0199.");
		goToError();
	} else problem.value = getErrorText(error);
}

async function goToError() {
	await nextTick();
	document.querySelector<HTMLElement>("form [aria-invalid=true]")?.focus();
}
</script>
