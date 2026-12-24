<template>
	<!-- The first screen of a family that the camp does not know yet. The form ends at the bottom of a phone, in
	     reach of a thumb. -->
	<form
		class="page mx-auto flex min-h-full w-full max-w-md flex-col px-5 pb-6 pt-6 md:min-h-0 md:pt-16"
		novalidate
		@submit.prevent="save"
	>
		<h1 class="text-3xl-semibold text-ink-gray-9">{{ __("About you") }}</h1>
		<p class="mb-6 mt-2 text-p-lg text-ink-gray-6">
			{{ __("So that the camp knows who you are and can call you.") }}
		</p>
		<div class="mt-auto space-y-5 md:mt-0">
			<TextInput
				v-model="values.first_name"
				name="first_name"
				autocomplete="given-name"
				maxlength="140"
				required
				:label="__('First name')"
				:error="errors.first_name"
			/>
			<TextInput
				v-model="values.last_name"
				name="last_name"
				autocomplete="family-name"
				maxlength="140"
				:label="__('Last name')"
			/>
			<TextInput
				v-model="values.primary_phone"
				name="primary_phone"
				type="tel"
				autocomplete="tel"
				required
				:label="__('Mobile phone')"
				:error="errors.primary_phone"
			/>
			<Checkbox
				v-model="values.text_me"
				padded
				size="md"
				class="-mx-3 w-[calc(100%+1.5rem)]"
				:label="__('Text me about camp')"
				:description="text_terms"
			/>
			<ErrorMessage class="!text-base" :message="problem" />
			<Button
				type="submit"
				variant="solid"
				size="lg"
				class="main-action min-h-12 w-full"
				:loading="isSaving"
				:label="__('Continue')"
			/>
		</div>
	</form>
</template>

<script setup lang="ts">
import {
	Button,
	Checkbox,
	ErrorMessage,
	FrappeResponseError,
	TextInput,
	useCall,
} from "frappe-ui";
import { nextTick, reactive, ref } from "vue";

import { boot, type AboutYou } from "@/boot";
import { __ } from "@/translate";

document.title = `${__("About you")} · ${boot.camp.name}`;

const { first_name, last_name, text_terms } = boot.account as AboutYou;
const values = reactive({
	first_name,
	last_name: last_name || "",
	primary_phone: "",
	text_me: false,
});
const errors = reactive({ first_name: "", primary_phone: "" });
const problem = ref("");
const isSaving = ref(false);

const { submit } = useCall<null, typeof values>({
	url: "/api/v2/method/campit.accounts.save_about_you",
	method: "POST",
	immediate: false,
});

async function save() {
	errors.first_name = values.first_name.trim() ? "" : __("Enter your first name.");
	errors.primary_phone = values.primary_phone.trim()
		? ""
		: __("Enter your mobile phone number.");
	problem.value = "";
	if (errors.first_name || errors.primary_phone) return goToError();

	isSaving.value = true;
	try {
		await submit(values);
		// The app opens now, at the address that brought the family here.
		window.location.reload();
	} catch (error) {
		isSaving.value = false;
		explain(error);
	}
}

function explain(error: unknown) {
	if (!(error instanceof FrappeResponseError)) {
		problem.value = __("This did not work. Check your internet connection, and try again.");
	} else if (error.type === "InvalidPhoneNumberError") {
		errors.primary_phone = __("Enter a phone number, such as +1 555 010 0199.");
		goToError();
	} else problem.value = error.message.replace(`${error.type}: `, "");
}

async function goToError() {
	await nextTick();
	document.querySelector<HTMLElement>("[aria-invalid]")?.focus();
}
</script>
