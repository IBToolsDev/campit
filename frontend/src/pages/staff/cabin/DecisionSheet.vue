<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What a camper decided about faith today. -->
	<AppSheet v-model:open="isOpen" :title="__('Record a Decision')">
		<form class="space-y-5" novalidate @submit.prevent="save">
			<ChoiceField
				v-model="values.decision_type"
				required
				:label="__('What did {0} decide?', [camper.first_name])"
				:choices="KINDS"
				:error="problem"
			/>
			<Textarea
				v-model="values.notes"
				:rows="3"
				maxlength="2000"
				:label="__('Notes')"
				:description="__('Only you and the camp managers can read this.')"
			/>
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="__('Save')"
			/>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button, Textarea, toast } from "frappe-ui";
import { reactive, ref, watch } from "vue";

import { getErrorText, post, useKey } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { __ } from "@/translate";

import type { Camper } from "./camper";

const props = defineProps<{ camper: Camper }>();
const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [] }>();

const KINDS = [
	{ value: "Salvation", label: __("Salvation") },
	{ value: "Rededication", label: __("Rededication") },
	{ value: "Baptism Request", label: __("Baptism Request") },
	{ value: "Call to Ministry", label: __("Call to Ministry") },
	{ value: "Question About Faith", label: __("Question About Faith") },
	{ value: "Other", label: __("Other") },
];

const values = reactive({ decision_type: "", notes: "" });
const problem = ref("");
const isSaving = ref(false);
let getKey = useKey();

watch(isOpen, () => {
	values.decision_type = values.notes = problem.value = "";
	getKey = useKey();
});

async function save() {
	problem.value = values.decision_type ? "" : __("Choose one.");
	if (problem.value) return;
	isSaving.value = true;
	const change = { registration: props.camper.registration, ...values };
	try {
		await post("campit.decisions.record_decision", { ...change, send_key: getKey(change) });
		isOpen.value = false;
		toast.success(__("Saved"));
		emit("saved");
	} catch (error) {
		problem.value = getErrorText(error);
	}
	isSaving.value = false;
}
</script>
