<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The waivers at the end of the health form, each for one registration, and one name that signs them all. -->
	<section
		v-for="consent in consents"
		:key="getId(consent)"
		class="space-y-5 border-t border-outline-gray-2 pt-6"
		:aria-label="consent.title"
	>
		<div>
			<h2 class="text-xl-semibold text-ink-gray-9">{{ consent.title }}</h2>
			<p class="text-p-lg text-ink-gray-7">{{ getSession(consent) }}</p>
		</div>
		<CorrectionNote v-if="consent.note" :note="consent.note" />
		<p v-if="consent.description" class="whitespace-pre-line text-p-lg text-ink-gray-7">
			{{ consent.description }}
		</p>
		<SignedText v-if="consent.body" :body="consent.body" />
		<FormQuestions
			v-if="consent.questions.length"
			:questions="consent.questions"
			:answers="getAnswers(consent)"
			:errors="answerErrors[getId(consent)]"
			:last="consent.is_again ? consent : undefined"
			@update:answers="answers[getId(consent)] = $event"
			@uploading="emit('uploading', getId(consent), $event)"
		/>
		<Checkbox
			v-if="consent.requires_signature"
			padded
			size="md"
			class="min-h-11 w-full justify-center !px-0"
			required
			:label="__('I agree')"
			:error="agreed.has(getId(consent)) ? '' : agreeErrors[getId(consent)]"
			:model-value="agreed.has(getId(consent))"
			@update:model-value="agree(consent, !!$event)"
		/>
	</section>
	<TextInput
		v-if="needsName"
		v-model="signerName"
		required
		maxlength="140"
		autocomplete="off"
		:label="__('Your full name')"
		:description="__('Your typed name is your signature.')"
		:error="signerName.trim() ? '' : nameError"
	/>
</template>

<script setup lang="ts">
import { Checkbox, TextInput } from "frappe-ui";
import { computed, reactive, ref } from "vue";

import { getErrors } from "@/forms/errors";
import FormQuestions from "@/forms/FormQuestions.vue";
import { getSent, type Answers } from "@/forms/rule";
import SignedText from "@/forms/SignedText.vue";
import { __ } from "@/translate";

import CorrectionNote from "../forms/CorrectionNote.vue";
import type { HealthForm } from "./types";

type Consent = HealthForm["consents"][number];

const props = defineProps<{ consents: Consent[] }>();
const emit = defineEmits<{ uploading: [consent: string, isUploading: boolean] }>();

/** With the version, so that nobody has agreed to a text that the camp changed meanwhile. */
const getId = (consent: Consent) => [consent.name, consent.registration, consent.version].join();
const getSession = (consent: Consent) =>
	consent.people.find((one) => one.registration === consent.registration)?.session_title;

const answers = reactive<Record<string, Answers>>({});
const getAnswers = (consent: Consent) => answers[getId(consent)] || consent.answers;
const agreed = reactive(new Set<string>());
const signerName = ref("");
const needsName = computed(() => props.consents.some((consent) => consent.requires_signature));

function agree(consent: Consent, isAgreed: boolean) {
	if (isAgreed) agreed.add(getId(consent));
	else agreed.delete(getId(consent));
}

const answerErrors = ref<Record<string, Record<string, string>>>({});
const agreeErrors = ref<Record<string, string>>({});
const nameError = ref("");

defineExpose({
	/** Mark what is missing. True when nothing is. */
	check(): boolean {
		const { consents } = props;
		answerErrors.value = Object.fromEntries(
			consents.map((one) => [getId(one), getErrors(one.questions, getAnswers(one))])
		);
		const open = consents.filter((one) => one.requires_signature && !agreed.has(getId(one)));
		agreeErrors.value = Object.fromEntries(
			open.map((one) => [getId(one), __("Please tick I agree.")])
		);
		const isMissing = needsName.value && !signerName.value.trim();
		nameError.value = isMissing ? __("Please type your full name.") : "";
		const hasError = Object.values(answerErrors.value).some((one) => Object.keys(one).length);
		return !hasError && !open.length && !isMissing;
	},

	/** What the camp refused in the answers. It does not say in which waiver. */
	mark(errors: Record<string, string>) {
		answerErrors.value = Object.fromEntries(props.consents.map((one) => [getId(one), errors]));
	},

	/** Each waiver as campit.health_form.confirm_health_form() takes it. */
	getSigned: () =>
		props.consents.map((consent) => ({
			form: consent.name,
			registration: consent.registration,
			version: consent.version,
			answers: getSent(consent.questions, getAnswers(consent)),
			signer_name: signerName.value,
			agreed: agreed.has(getId(consent)),
		})),
});
</script>
