<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<StepPage
		:title="__('Questions for {0}', [name])"
		:step="step"
		:steps="steps"
		:back="back"
		:action="__('Continue')"
		:is-busy="!!uploading.size"
		:busy-text="__('Adding the file...')"
		@next="goOn"
	>
		<section v-for="form in forms" :key="form.name" class="space-y-5">
			<h2 v-if="forms.length > 1" class="text-xl-semibold text-ink-gray-9">
				{{ form.title }}
			</h2>
			<p v-if="form.description" class="whitespace-pre-line text-p-lg text-ink-gray-7">
				{{ form.description }}
			</p>
			<FormQuestions
				:questions="form.questions"
				:answers="answers[form.name] || {}"
				:errors="errors[form.name]"
				@update:answers="answers[form.name] = $event"
				@uploading="$event ? uploading.add(form.name) : uploading.delete(form.name)"
			/>
		</section>

		<fieldset
			v-for="line in lines.filter(({ place }) => place.items.length)"
			:key="line.session"
		>
			<legend class="mb-3 text-xl-semibold text-ink-gray-9">
				{{ __("Extras for {0}", [line.place.title]) }}
			</legend>
			<p v-if="getRefusal(line)" role="alert" class="mb-3 text-base text-ink-red-7">
				{{ getRefusal(line) }}
			</p>
			<div class="space-y-3">
				<PickRow
					v-for="extra in line.place.items"
					:key="extra.item"
					:label="extra.item"
					:disabled="extra.left === 0 && !line.items.includes(extra.item)"
					:model-value="line.items.includes(extra.item)"
					@update:model-value="setExtra(line, extra.item, $event)"
				>
					<span
						v-if="extra.price && !isPaidByGroup(register, line.session)"
						class="block text-base-medium text-ink-gray-8"
					>
						{{ formatMoney(extra.price) }}
					</span>
					<span v-if="extra.description" class="block">{{ extra.description }}</span>
					<span
						v-if="extra.left !== null"
						class="block text-base-medium text-ink-amber-8"
					>
						{{ extra.left ? __("{0} left", [extra.left]) : __("None left") }}
					</span>
				</PickRow>
			</div>
		</fieldset>

		<TextInput
			v-if="lines.some(({ place }) => asksRoommate(place))"
			v-model="cart.roommates[person]"
			maxlength="140"
			:label="
				isOwn
					? __('{0}: whom would you like to be with?', [register.cabin_label])
					: __('{0}: whom would {1} like to be with?', [register.cabin_label, name])
			"
			:description="__('One or two friends. The camp tries, but cannot promise it.')"
		/>
	</StepPage>
</template>

<script setup lang="ts">
import { TextInput } from "frappe-ui";
import { computed, reactive, ref } from "vue";
import { useRouter } from "vue-router";

import PickRow from "@/components/PickRow.vue";
import StepPage from "@/components/StepPage.vue";
import { getErrors } from "@/forms/errors";
import FormQuestions from "@/forms/FormQuestions.vue";
import { formatMoney } from "@/money";

import { asksRoommate, cart, getLine, getLines, refusals, type Line } from "./cart";
import { isPaidByGroup, type Step } from "./types";

const props = defineProps<Step>();
const router = useRouter();

const isOwn = props.person === props.register.person;
const name = [...props.register.children, ...props.register.people].find(
	(one) => one.name === props.person
)!.first_name;

const lines = computed(() =>
	getLines(props.register).filter((line) => line.attendee === props.person)
);
/** Camp weeks with the same form ask its questions once. */
const forms = computed(() => {
	const all = lines.value.map(({ place }) => place.question_set).filter((form) => form !== null);
	return all.filter(
		(form, index) =>
			form.questions.length && all.findIndex((other) => other.name === form.name) === index
	);
});

cart.answers[props.person] ||= {};
cart.roommates[props.person] ||= "";
const answers = cart.answers[props.person];
const uploading = reactive(new Set<string>());

/** What the server refused, by form, until the family goes on. */
const errors = ref<Record<string, Record<string, string>>>({});
for (const line of lines.value) {
	const refusal = refusals.value.find(
		({ attendee, session }) => attendee === props.person && session === line.session
	);
	if (refusal && line.place.question_set)
		errors.value[line.place.question_set.name] = refusal.answers;
}

const getRefusal = (line: Line) =>
	refusals.value.find(
		({ attendee, session, item }) =>
			item && attendee === line.attendee && session === line.session
	)?.message;

function setExtra(line: Line, item: string, isPicked: boolean) {
	const { items } = getLine(line.attendee, line.session)!;
	if (isPicked) items.push(item);
	else items.splice(items.indexOf(item), 1);
}

function goOn() {
	errors.value = Object.fromEntries(
		forms.value.map((form) => [form.name, getErrors(form.questions, answers[form.name] || {})])
	);
	if (Object.values(errors.value).some((found) => Object.keys(found).length)) return;
	refusals.value = refusals.value.filter(({ attendee }) => attendee !== props.person);
	router.push(props.next);
}
</script>
