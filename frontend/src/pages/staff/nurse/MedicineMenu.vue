<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the nurse can do with a medicine of the camp: end it, count it, and give it back. -->
	<Dropdown :options="options" align="end">
		<Button
			size="lg"
			variant="ghost"
			class="size-11 shrink-0"
			icon="lucide-ellipsis-vertical"
			:label="__('More for {0}', [name])"
			:loading="isSaving"
		/>
	</Dropdown>
	<AskSheet :asked="asked" />
</template>

<script setup lang="ts">
import { Button, Dropdown, toast } from "frappe-ui";
import { computed, ref } from "vue";

import { getErrorText } from "@/api";
import { __ } from "@/translate";

import AskSheet from "./AskSheet.vue";
import { useAsk } from "./useAsk";

const props = defineProps<{
	medication: string;
	name: string;
	countLeft: number | null;
	countPerDose: number | null;
	/** A stopped medicine can only go home. */
	isStopped?: boolean;
}>();
const emit = defineEmits<{ changed: [] }>();

const { asked, ask, send } = useAsk();
const isSaving = ref(false);

const options = computed(() => [
	...(props.isStopped
		? []
		: [
				{ label: __("Stop"), icon: "lucide-octagon-x", onClick: stop },
				{ label: __("Count Again"), icon: "lucide-calculator", onClick: count },
		  ]),
	{ label: __("Returned"), icon: "lucide-package-check", onClick: giveBack },
	{ label: __("Not Returned"), icon: "lucide-package-x", onClick: keep },
]);

/** Send what the nurse decided. A step that she left empty by going back changes nothing. */
async function change(method: string, values: Record<string, unknown>) {
	isSaving.value = true;
	try {
		const done = await send(`campit.cmp_health.medicines.${method}`, {
			medication: props.medication,
			...values,
		});
		if (done !== false) emit("changed");
	} catch (error) {
		toast.error(getErrorText(error));
	}
	isSaving.value = false;
}

async function stop() {
	const reason = await ask({
		kind: "text",
		title: __("Stop {0}", [props.name]),
		text: __("From now on nobody gives it. The camp keeps it until it goes home."),
		label: __("Why?"),
		action: __("Stop"),
	});
	if (reason) await change("stop", { reason });
}

async function count() {
	const count_left = await ask({
		kind: "number",
		title: props.name,
		text: props.countPerDose ? __("Campit expects {0}.", [props.countLeft!]) : undefined,
		label: __("How many are there now?"),
	});
	if (count_left === undefined) return;
	// Nobody counted it so far.
	const count_per_dose =
		props.countPerDose ||
		(await ask({
			kind: "number",
			title: props.name,
			label: __("How many does the camper take at once?"),
			value: "1",
		}));
	if (count_per_dose) await change("count_again", { count_left, count_per_dose });
}

async function giveBack() {
	const count_returned = await ask({
		kind: props.countPerDose ? "number" : "yes",
		title: __("Returned"),
		text: __("{0} goes home with the camper.", [props.name]),
		label: __("How many go home?"),
		value: props.countPerDose ? String(props.countLeft) : "",
		action: __("Returned"),
	});
	if (count_returned !== undefined) await change("give_back", { count_returned });
}

async function keep() {
	const not_returned = await ask({
		kind: "text",
		title: __("Not Returned"),
		text: __("{0} does not go home with the camper.", [props.name]),
		label: __("Where is it?"),
	});
	if (not_returned) await change("give_back", { not_returned });
}
</script>
