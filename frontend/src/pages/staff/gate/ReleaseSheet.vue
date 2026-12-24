<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- A Camp Manager releases children to somebody who is not on their list, with a name and a reason. -->
	<ReasonSheet
		v-model:open="isOpen"
		:title="__('Somebody else')"
		:action="__('Release {0}', [names])"
		:is-disabled="!!question && !isSure"
		:send="release"
	>
		<p class="text-p-lg text-ink-gray-7">
			{{
				__(
					"{0} would leave with an adult who is not on the pickup list. The other Camp Managers get a notice.",
					[names]
				)
			}}
		</p>
		<TextInput
			v-model="adult"
			maxlength="140"
			required
			autocomplete="off"
			autocapitalize="words"
			:label="__('First and last name of the adult')"
			:error="missing"
			@update:model-value="forget"
		/>
		<!-- A tick, and not only another button, because a second tap can be an accident. -->
		<div v-if="question" class="space-y-2">
			<p
				role="alert"
				class="flex gap-2 rounded-5 border-2 border-outline-red-4 bg-surface-red-2 px-4 py-3 text-p-lg text-ink-red-8"
			>
				<span class="lucide-octagon-x mt-1 size-5 shrink-0" aria-hidden="true" />
				<span>{{ question }}</span>
			</p>
			<PickRow v-model="isSure" :label="__('Yes, {0} leaves with this adult', [names])" />
		</div>
	</ReasonSheet>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { ref, watch } from "vue";

import PickRow from "@/components/PickRow.vue";
import { __ } from "@/translate";

import ReasonSheet from "./ReasonSheet.vue";

const props = defineProps<{
	/** Whom the sheet releases, in words. */
	names: string;
	/** The release. It returns the question that a Camp Manager has to answer first, if there is one. */
	send: (adult: string, reason: string, isConfirmed: boolean) => Promise<string>;
}>();
const isOpen = defineModel<boolean>("open", { required: true });

const adult = ref("");
const missing = ref("");
const question = ref("");
const isSure = ref(false);
watch(isOpen, () => {
	adult.value = missing.value = "";
	forget();
});

/** Another name is another question. */
function forget() {
	question.value = "";
	isSure.value = false;
}

/** Returns whether the sheet stays open. */
async function release(reason: string): Promise<boolean> {
	missing.value = adult.value.trim() ? "" : __("Enter the name.");
	if (missing.value) return true;
	question.value = await props.send(adult.value.trim(), reason, isSure.value);
	isSure.value = false;
	return !!question.value;
}
</script>
