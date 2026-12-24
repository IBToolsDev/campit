<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The questions of a form, as get_questions() sends them. The screen around it keeps the answers, checks
	     them with getErrors(), sends getSent() and passes the server's answer_errors back as errors. -->
	<div class="form-questions space-y-5">
		<div
			v-if="problems.length"
			ref="summary"
			tabindex="-1"
			class="problems rounded-5 border border-outline-red-3 p-3 text-base text-ink-gray-8"
		>
			<p class="text-base-semibold">{{ __("Please check these answers") }}</p>
			<ul>
				<li v-for="question in problems" :key="question.fieldname">
					<button
						type="button"
						class="min-h-11 text-start underline"
						@click="goTo(question)"
					>
						{{ question.label }}
					</button>
				</li>
			</ul>
		</div>

		<template v-for="question in shown" :key="question.fieldname">
			<Checkbox
				v-if="question.question_type === 'Check'"
				:id="getId(question)"
				padded
				size="md"
				class="min-h-11 w-full justify-center"
				:label="question.label"
				:required="!!question.is_required"
				:description="getHelp(question)"
				:error="getError(question)"
				:model-value="getValues(question, answers[question.fieldname])[0] === 'Yes'"
				@update:model-value="set(question, !!$event)"
			/>

			<fieldset
				v-else-if="question.question_type === 'Multi Select'"
				:id="getId(question)"
				:aria-describedby="`${getId(question)}-note`"
			>
				<legend data-slot="label">
					{{ question.label }}<RequiredIndicator :required="!!question.is_required" />
				</legend>
				<Checkbox
					v-for="choice in question.options"
					:key="choice"
					padded
					size="md"
					class="min-h-11 w-full justify-center"
					:label="choice"
					:model-value="
						getValues(question, answers[question.fieldname]).includes(choice)
					"
					@update:model-value="choose(question, choice, !!$event)"
				/>
				<p
					:id="`${getId(question)}-note`"
					class="whitespace-pre-line text-p-sm"
					:class="getError(question) ? 'is-error' : 'text-ink-gray-6'"
				>
					{{ getError(question) || getHelp(question) }}
				</p>
			</fieldset>

			<AttachQuestion
				v-else-if="question.question_type === 'Attach'"
				:id="getId(question)"
				:label="question.label"
				:required="!!question.is_required"
				:description="getHelp(question)"
				:error="getError(question)"
				:model-value="getText(question)"
				@update:model-value="set(question, $event)"
				@uploading="setUploading(question, $event)"
			/>

			<ChoiceField
				v-else-if="question.question_type === 'Choice'"
				:id="getId(question)"
				:label="question.label"
				:description="getHelp(question)"
				:choices="question.choices!"
				:required="!!question.is_required"
				:error="getError(question)"
				:model-value="getText(question)"
				@update:model-value="set(question, $event)"
			/>

			<component
				:is="getControl(question)"
				v-else
				:id="getId(question)"
				size="lg"
				variant="outline"
				class="w-full"
				:label="question.label"
				:required="!!question.is_required"
				:description="getHelp(question)"
				:error="getError(question)"
				:model-value="getModel(question)"
				v-bind="getExtra(question)"
				@update:model-value="set(question, $event ?? '')"
			/>
			<!-- What belongs to this question, such as the medicines after a Yes. -->
			<slot :name="question.fieldname" />
		</template>
	</div>
</template>

<script setup lang="ts">
import { Checkbox, Select, Textarea, TextInput } from "frappe-ui";
import { computed, nextTick, reactive, useId, useTemplateRef, watch, type Component } from "vue";

import AttachQuestion from "./AttachQuestion.vue";
import RequiredIndicator from "./RequiredIndicator.vue";
import ChoiceField from "@/components/ChoiceField.vue";
import { isFromLastTime, type LastAnswers } from "./lastTime";
import { getShown, getValues, isBlank, type Answer, type Answers, type Question } from "./rule";
import { __ } from "@/translate";

const props = withDefaults(
	defineProps<{
		questions: Question[];
		/** By answer name, such as {"shirt": "Small"}. */
		answers: Answers;
		errors?: Record<string, string>;
		/** What the answers started from, for a form that is due again. */
		last?: LastAnswers;
	}>(),
	{ errors: () => ({}), last: undefined }
);
const emit = defineEmits<{
	"update:answers": [answers: Answers];
	/** Whether a file is still on its way. The screen waits with its button. */
	uploading: [isUploading: boolean];
}>();

const prefix = useId();
const summary = useTemplateRef<HTMLElement>("summary");
const shown = computed(() => getShown(props.questions, props.answers));
const problems = computed(() =>
	shown.value.filter((question) => props.errors[question.fieldname])
);

/** The types that are a line to type in, with the keyboard or picker that a phone shows for each. */
const INPUTS: Partial<Record<Question["question_type"], Record<string, string>>> = {
	Date: { type: "date" },
	Time: { type: "time" },
	Email: { type: "email", autocomplete: "email" },
	Phone: { type: "tel", autocomplete: "tel" },
	Int: { inputmode: "numeric" },
};

/** The questions answered since the last check. The box at the top stays, so that nothing jumps under the thumb. */
const answered = reactive(new Set<string>());

watch(
	() => props.errors,
	async () => {
		answered.clear();
		await nextTick();
		summary.value?.focus();
	}
);

const getId = (question: Question) => `${prefix}-${question.fieldname}`;

const getError = ({ fieldname }: Question) =>
	answered.has(fieldname) ? undefined : props.errors[fieldname];

/** What helps to answer *question*, and what became of the answer of last time. */
function getHelp(question: Question): string | undefined {
	const { fieldname, help_text } = question;
	const lines = [help_text];
	if (isFromLastTime(question, props.answers, props.last)) lines.push(__("From last time"));
	else if (props.last?.open.includes(fieldname) && isBlank(question, props.answers[fieldname]))
		lines.push(__("You answered this last time. Please answer it again."));
	return lines.filter(Boolean).join("\n") || undefined;
}

const getText = (question: Question) => String(props.answers[question.fieldname] ?? "");

/** A Select with no answer yet shows its placeholder, not the "No answer" choice. */
function getModel(question: Question): string | null {
	if (question.question_type === "Select" && props.answers[question.fieldname] === undefined)
		return null;
	return getText(question);
}

function getControl(question: Question): Component {
	if (question.question_type === "Select") return Select;
	return question.question_type === "Small Text" ? Textarea : TextInput;
}

function getExtra(question: Question): Record<string, unknown> {
	if (question.question_type !== "Select")
		return { ...INPUTS[question.question_type], ...question.input };
	const options = (question.options || []).map((choice) => ({ label: choice, value: choice }));
	// A way back to no answer, where one is allowed.
	if (!question.is_required) options.unshift({ label: __("No answer"), value: "" });
	return { options, placeholder: __("Choose one") };
}

function set(question: Question, answer: Answer): void {
	answered.add(question.fieldname);
	emit("update:answers", { ...props.answers, [question.fieldname]: answer });
}

const uploads = new Set<string>();
function setUploading(question: Question, isUploading: boolean): void {
	if (isUploading) uploads.add(question.fieldname);
	else uploads.delete(question.fieldname);
	emit("uploading", uploads.size > 0);
}

function choose(question: Question, choice: string, isChosen: boolean): void {
	const chosen = new Set(getValues(question, props.answers[question.fieldname]));
	if (isChosen) chosen.add(choice);
	else chosen.delete(choice);
	set(
		question,
		(question.options || []).filter((option) => chosen.has(option))
	);
}

function goTo(question: Question): void {
	const field = document.getElementById(getId(question));
	const control = field?.matches("input, textarea, button")
		? field
		: field?.querySelector<HTMLElement>("input, textarea, button");
	control?.focus();
}
</script>

<style>
/* Labels that are easy to read, and controls that a finger can hit. */
.form-questions [data-slot="label"] {
	display: block;
	font-size: 0.9375rem;
	color: var(--ink-gray-8);
}
/* "From last time" has a line of its own. */
.form-questions [data-slot="description"] {
	white-space: pre-line;
}
.form-questions
	:is(input:not([type="checkbox"], [type="radio"], [type="file"]), textarea, [role="combobox"]) {
	min-height: 2.75rem;
}
/* frappe-ui's red for errors is too light to read on a white or a dark page. */
.form-questions :is([data-slot="error"], .is-error) {
	color: var(--ink-red-7);
}
</style>
