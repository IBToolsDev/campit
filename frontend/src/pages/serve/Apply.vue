<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The application: the birth date when the camp does not have it, the questions, and the referees. -->
	<LoadState :resource="form">
		<PageBody v-if="!form.data!.can_apply" :title="__('Apply to serve')">
			<template #top><BackLink to="/serve" /></template>
			<EmptyState
				drawing="whistle"
				:title="__('You cannot apply here now')"
				:body="form.data!.why_not!"
			>
				<ContactLinks v-bind="form.data!.contact" />
			</EmptyState>
		</PageBody>
		<BirthDate
			v-else-if="form.data!.needs_birth_date"
			:person="form.data!.person"
			:steps="steps"
			@saved="form.reload()"
		/>
		<Questions
			v-else-if="isReady && step === 'apply'"
			:form="form.data!.form!"
			:errors="answerErrors"
			:step="steps - (needed ? 1 : 0)"
			:steps="steps"
			:is-last="!needed"
			:problem="problem"
			:is-sending="isSending"
			@next="needed ? router.push('/serve/referees') : send()"
		/>
		<Referees
			v-else-if="isReady"
			:steps="steps"
			:problem="problem"
			:is-sending="isSending"
			@next="send"
		/>
	</LoadState>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { getErrorText, post, Refusal, useKey, useRead } from "@/api";
import BackLink from "@/components/BackLink.vue";
import ContactLinks from "@/components/ContactLinks.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import { getErrors } from "@/forms/errors";
import { getSent } from "@/forms/rule";
import { __ } from "@/translate";

import BirthDate from "./BirthDate.vue";
import { draft, emptyDraft, openDraft } from "./draft";
import Questions from "./Questions.vue";
import Referees from "./Referees.vue";
import type { ApplicationForm } from "./types";

const props = defineProps<{ step: "apply" | "referees" }>();
const router = useRouter();

const form = useRead<ApplicationForm>("campit.staff_applications.get_application_form");
const questions = computed(() => form.data!.form!.questions);
const needed = computed(() => form.data!.references_needed);

/** Whether the camp asked for the birth date first, which was a step too. */
const askedBirthDate = ref(false);
const steps = computed(() => 1 + (needed.value ? 1 : 0) + (askedBirthDate.value ? 1 : 0));

const isReady = ref(false);
watch(
	() => form.data,
	(data) => {
		if (!data) return;
		askedBirthDate.value ||= data.needs_birth_date;
		isReady.value = data.can_apply && !data.needs_birth_date;
		if (isReady.value) openDraft(data.person, needed.value);
		// The questions come first, also for someone who opens the address of the referees.
		const isLost =
			!needed.value || Object.keys(getErrors(questions.value, draft.answers)).length;
		if (isReady.value && props.step === "referees" && isLost) router.replace("/serve/apply");
	},
	{ immediate: true }
);

/** What the server refused, by question. */
const answerErrors = ref<Record<string, string>>({});
const problem = ref("");
const isSending = ref(false);
const getKey = useKey();
watch(
	() => props.step,
	() => (problem.value = "")
);

async function send() {
	const change = {
		answers: getSent(questions.value, draft.answers),
		referees: draft.referees,
	};
	problem.value = "";
	isSending.value = true;
	try {
		await post("campit.staff_applications.send_application", {
			...change,
			send_key: getKey(change),
		});
		emptyDraft();
		// The whole app, because the tab Staff shows from now on.
		window.location.assign("/camp/serve");
	} catch (error) {
		isSending.value = false;
		explain(error);
	}
}

function explain(error: unknown) {
	if (!(error instanceof Refusal)) {
		problem.value = __(
			"The connection was lost. Tap Send application again: nothing is sent twice."
		);
		return;
	}
	answerErrors.value = error.answer.answer_errors?.errors || {};
	if (Object.keys(answerErrors.value).length) router.push("/serve/apply");
	else problem.value = getErrorText(error);
}
</script>
