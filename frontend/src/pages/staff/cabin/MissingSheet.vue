<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Who is missing, and then the phone of the camp: a message can wait in a pocket. -->
	<AppSheet v-model:open="isOpen" :title="__('Report Missing')">
		<div v-if="isTold" class="space-y-5">
			<p role="status" class="text-p-lg text-ink-gray-9">
				{{ __("The camp managers have been told.") }}
				{{ phone ? __("Call the camp now:") : __("Go to one of them now.") }}
			</p>
			<CallButton v-if="phone" :phone="phone" />
			<p class="text-p-lg text-ink-gray-7">
				{{ __("Tell the camp at once when you find them.") }}
			</p>
			<Button
				size="lg"
				variant="ghost"
				class="min-h-11 w-full"
				:label="__('Close')"
				@click="isOpen = false"
			/>
		</div>
		<form v-else class="space-y-5" novalidate @submit.prevent="send">
			<fieldset>
				<legend data-slot="label" class="mb-2">{{ __("Who is missing?") }}</legend>
				<!-- The button below it stays in sight, on a wide screen too. -->
				<div class="space-y-2 md:-m-1 md:max-h-[45vh] md:overflow-y-auto md:p-1">
					<PickRow
						v-for="camper in campers"
						:key="camper.registration"
						:model-value="missing.includes(camper.registration)"
						:label="getName(camper)"
						@update:model-value="pick(camper.registration, $event)"
					>
						<template #prefix>
							<Avatar
								class="size-10 shrink-0 text-lg-medium"
								:label="camper.first_name"
								:image="getPhoto(camper)"
								aria-hidden="true"
							/>
						</template>
					</PickRow>
				</div>
			</fieldset>
			<div class="space-y-3 bg-surface-base max-md:sticky max-md:bottom-0 max-md:pt-3">
				<div v-if="problem" role="alert" class="space-y-3 text-p-lg text-ink-red-7">
					<p>{{ problem }}</p>
					<p v-if="hasFailed && phone">{{ __("Call the camp now:") }}</p>
				</div>
				<CallButton v-if="phone && (hasFailed || isSending)" :phone="phone" />
				<Button
					type="submit"
					size="lg"
					:variant="hasFailed ? 'outline' : 'solid'"
					theme="red"
					class="stop-action min-h-12 w-full"
					:loading="isSending"
					:label="hasFailed ? __('Try again') : __('Tell the Camp Managers')"
				/>
				<p class="text-center text-p-base text-ink-gray-7">
					{{ __("Each of them gets a message at once.") }}
				</p>
			</div>
		</form>
	</AppSheet>
</template>

<script setup lang="ts">
import { Avatar, Button } from "frappe-ui";
import { ref, watch } from "vue";

import { getErrorText, post, useKey } from "@/api";
import AppSheet from "@/components/AppSheet.vue";
import PickRow from "@/components/PickRow.vue";
import { __ } from "@/translate";

import CallButton from "./CallButton.vue";
import { getName, getPhoto, type Camper } from "./camper";

const props = defineProps<{
	/** All of them, because a child can be missing before the gate or after the nurse had them. */
	campers: Camper[];
	/** The only one whom the counselor has not seen. */
	guess?: Camper;
	phone: string | null;
}>();
const isOpen = defineModel<boolean>("open", { required: true });

const missing = ref<string[]>([]);
const problem = ref("");
const isSending = ref(false);
const hasFailed = ref(false);
const isTold = ref(false);
/** New each time the sheet opens, or the same camper missing again tonight would tell nobody. */
let getKey = useKey();

watch(isOpen, () => {
	if (!isOpen.value) return;
	getKey = useKey();
	missing.value = props.guess ? [props.guess.registration] : [];
	problem.value = "";
	hasFailed.value = isTold.value = false;
});

function pick(registration: string, isMissing: boolean) {
	missing.value = missing.value.filter((one) => one !== registration);
	if (isMissing) missing.value.push(registration);
}

async function send() {
	problem.value = missing.value.length ? "" : __("Choose who is missing.");
	if (problem.value) return;
	isSending.value = true;
	const change = { registrations: [...missing.value].sort() };
	try {
		await post("campit.cabin_life.report_missing", { ...change, send_key: getKey(change) });
		isTold.value = true;
	} catch (error) {
		problem.value = getErrorText(error);
		hasFailed.value = true;
	}
	isSending.value = false;
}
</script>
