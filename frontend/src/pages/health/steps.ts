// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** The steps of the health form, the questions of each, and what still lacks an answer. The server decides in the
 * end (get_missing in campit/health_form.py). */

import { formatDay } from "@/dates";
import { getErrors } from "@/forms/errors";
import { getRows, type AnswerRow } from "@/forms/lastTime";
import type { Question } from "@/forms/rule";
import { __ } from "@/translate";

import type { HealthForm, Paper } from "./types";

export type StepName = "food" | "health" | "doctor" | "contacts" | "sign";
/** The one screen of a form that was finished for an earlier season. */
export const AGAIN = "again";

const YES = { value: "Yes", label: __("Yes") };
const NO = { value: "No", label: __("No") };
const LONGEST = { maxlength: "140", autocomplete: "off" };
/** The question of the first step that is no field of the form: whether to copy from another child. */
export const SAME_AS = "same_as";
/** The answer to it of a family that types them. */
export const DIFFERENT = "different";

const ask = (fieldname: string, label: string, help_text?: string): Question => ({
	fieldname,
	label,
	help_text,
	question_type: "Choice",
	choices: [YES, NO],
	is_required: true,
});

const after = (question: string, value: string, field: Omit<Question, "depends_on_field">): Question => ({
	is_required: true,
	...field,
	depends_on_field: question,
	depends_on_value: value,
});

const TITLES: Record<StepName | typeof AGAIN, string> = {
	again: __("{0}: health form"),
	food: __("{0}: allergies and food"),
	health: __("{0}: health and medicines"),
	doctor: __("{0}: doctor and insurance"),
	contacts: __("{0}: emergency contacts"),
	sign: __("{0}: your permission"),
};

/** The parts of the one screen in a new season. */
export const PARTS: [StepName, string][] = [
	["food", __("Allergies and food")],
	["health", __("Health and medicines")],
	["doctor", __("Doctor and insurance")],
	["contacts", __("Emergency contacts")],
	["sign", __("Your permission")],
];

/** The photos of papers, each after a question. */
export const PAPERS: {
	name: Paper;
	after: string;
	label: string;
	description?: string;
}[] = [
	{
		name: "immunization_record",
		after: "immunizations_up_to_date",
		label: __("Immunization record"),
		description: __("A photo of the page is enough."),
	},
	{
		name: "insurance_card",
		after: "insurance_policy_number",
		label: __("Insurance card"),
	},
];

const FOOD = [
	ask("has_allergies", __("Any allergies?"), __("To food, insects, a medicine or anything else.")),
	after("has_allergies", "Yes", {
		fieldname: "allergies",
		label: __("Allergies, but not to food"),
		help_text: __("Such as bee stings or penicillin."),
		question_type: "Small Text",
		is_required: false,
	}),
	after("has_allergies", "Yes", {
		fieldname: "food_allergies",
		label: __("Food allergies"),
		help_text: __("Such as peanuts, milk or eggs."),
		question_type: "Small Text",
		is_required: false,
	}),
	after("has_allergies", "Yes", {
		fieldname: "allergy_severity",
		label: __("How bad is the worst reaction?"),
		question_type: "Choice",
		choices: [
			{ value: "Mild", label: __("Mild") },
			{ value: "Moderate", label: __("Moderate") },
			{ value: "Severe", label: __("Severe") },
		],
	}),
	after(
		"has_allergies",
		"Yes",
		ask(
			"needs_epinephrine",
			__("Is an EpiPen needed?"),
			__("Or another injection of epinephrine against a severe reaction.")
		)
	),
	ask("has_special_diet", __("A special diet?"), __("Such as vegetarian or gluten-free.")),
	after("has_special_diet", "Yes", {
		fieldname: "diet",
		label: __("What should the kitchen know?"),
		question_type: "Small Text",
	}),
];

const HEALTH = [
	ask("has_conditions", __("Any medical conditions?"), __("Such as asthma, diabetes or seizures.")),
	after("has_conditions", "Yes", {
		fieldname: "conditions",
		label: __("Which ones, and what helps?"),
		question_type: "Small Text",
	}),
	ask("has_activity_limits", __("Any activities to avoid?"), __("Such as swimming or climbing.")),
	after("has_activity_limits", "Yes", {
		fieldname: "activity_limits",
		label: __("Which ones, and why?"),
		question_type: "Small Text",
	}),
	ask("takes_medications", __("Any medicines at camp?"), __("Also an inhaler, an EpiPen or vitamins.")),
];

const NOTES: Question = {
	fieldname: "medical_notes",
	label: __("Anything else that the nurse should know?"),
	question_type: "Small Text",
};

const IMMUNIZATIONS: Question = {
	fieldname: "immunizations_up_to_date",
	label: __("Are the immunizations up to date?"),
	question_type: "Choice",
	choices: [YES, NO, { value: "Not Sure", label: __("Not sure") }],
};

const DOCTOR: Question[] = [
	{
		fieldname: "insurance_company",
		label: __("Health insurance"),
		question_type: "Data",
		input: LONGEST,
	},
	{
		fieldname: "insurance_policy_number",
		label: __("Policy number"),
		question_type: "Data",
		input: LONGEST,
	},
	{
		fieldname: "physician_name",
		label: __("Name of the doctor"),
		question_type: "Data",
		input: LONGEST,
	},
	{
		fieldname: "physician_phone",
		label: __("Phone of the doctor"),
		question_type: "Phone",
		input: LONGEST,
	},
];

const CONTACTS: Question[] = [
	{
		fieldname: "emergency_contact_name",
		label: __("Name of the first person"),
		question_type: "Data",
		is_required: true,
		input: LONGEST,
	},
	{
		fieldname: "emergency_contact_phone",
		label: __("Phone of the first person"),
		question_type: "Phone",
		is_required: true,
		input: LONGEST,
	},
	{
		fieldname: "emergency_contact_2_name",
		label: __("Name of a second person"),
		question_type: "Data",
		input: LONGEST,
	},
	{
		fieldname: "emergency_contact_2_phone",
		label: __("Phone of the second person"),
		question_type: "Phone",
		input: LONGEST,
	},
];

const PERMISSION = ask(
	"otc_permission",
	__("May the nurse give a medicine that you can buy without a prescription?")
);

/** The questions of *step*. A child who has the contacts of another one skips two steps, so the question about
 * immunizations moves to one that stays. */
export function getQuestions(
	step: StepName,
	form: HealthForm,
	isShort: boolean,
	asksSame: boolean
): Question[] {
	if (step === "food") return asksSame ? [getSameQuestion(form), ...FOOD] : FOOD;
	if (step === "health") return isShort ? [...HEALTH, IMMUNIZATIONS, NOTES] : [...HEALTH, NOTES];
	if (step === "doctor") return [IMMUNIZATIONS, ...DOCTOR];
	if (step === "contacts") return CONTACTS;
	return [
		{
			...PERMISSION,
			help_text: form.standing_orders.length
				? __("The camp has: {0}.", [form.standing_orders.join(", ")])
				: undefined,
			choices: [YES, NO, { value: "Call Me First", label: __("Call me first") }],
		},
	];
}

function getSameQuestion({ same_as }: HealthForm): Question {
	return {
		fieldname: SAME_AS,
		label: __("Emergency contacts, insurance and doctor"),
		question_type: "Choice",
		is_required: true,
		choices: [
			...same_as.map((child) => ({
				value: child.person,
				label: __("Same as {0}", [child.first_name]),
			})),
			{ value: DIFFERENT, label: __("Different") },
		],
	};
}

export const getTitle = (step: StepName | typeof AGAIN, name: string): string =>
	TITLES[step].replace("{0}", name);

/** The answers of *step* in plain words, with the papers that belong to it. */
export function getStepRows(step: StepName, form: HealthForm): AnswerRow[] {
	return getRows(getQuestions(step, form, false, false), form.values).flatMap((row) => {
		const paper = PAPERS.find(({ after }) => after === row.name);
		if (!paper) return [row];
		const day = form.documents[paper.name];
		const text = day ? __("Added: {0}", [formatDay(day)]) : __("Not added");
		return [row, { name: paper.name, label: paper.label, text }];
	});
}

/** The label of something on the form that someone else changed, and what it says now. */
export function describe(name: string, form: HealthForm): [string, string | undefined] {
	if (name === "medications")
		return [__("Medicines"), form.medications.map((one) => one.medication_name).join(", ")];
	const paper = PAPERS.find((one) => one.name === name);
	if (paper) return [paper.label, form.documents[paper.name] ? __("Added") : __("Removed")];
	const step = getStepOf(name, form)!;
	const question = getQuestions(step, form, false, false).find(({ fieldname }) => fieldname === name)!;
	const value = form.values[name];
	const choice = question.choices?.find((one) => one.value === value);
	return [question.label, choice?.label || value || __("No answer")];
}

type Values = Record<string, unknown>;

/** {answer name: what to do} of *questions*, which the screen can say before it asks the server. */
export function getProblems(
	questions: Question[],
	values: Values,
	medicines: unknown[]
): Record<string, string> {
	const problems = getErrors(questions, values as Record<string, string>);
	const names = questions.map((question) => question.fieldname);
	const has = (name: string) => names.includes(name);

	if (has("allergies") && values.has_allergies === "Yes" && !values.allergies && !values.food_allergies)
		problems.allergies = __("Please say what the camp needs to know.");
	if (has("takes_medications") && values.takes_medications === "Yes" && !medicines.length)
		problems.takes_medications = __("Add each medicine, or answer No.");
	if (has("takes_medications") && values.takes_medications === "No" && medicines.length)
		problems.takes_medications = __("Remove each medicine first, or answer Yes.");
	if (
		has("emergency_contact_2_name") &&
		!values.emergency_contact_2_name !== !values.emergency_contact_2_phone
	)
		problems[values.emergency_contact_2_name ? "emergency_contact_2_phone" : "emergency_contact_2_name"] =
			__("Give both the name and the phone number.");
	return problems;
}

/** What the camp has of the form and lacks an answer, with the step in which the family gives it. */
export const getGaps = (form: HealthForm): { label: string; step: StepName }[] =>
	PARTS.flatMap(([step]) =>
		Object.keys(getProblems(getQuestions(step, form, false, false), form.values, form.medications)).map(
			(name) => ({ label: describe(name, form)[0], step }),
		),
	);

const STEPS: StepName[] = ["food", "health", "doctor", "contacts", "sign"];
const SHORT: StepName[] = ["food", "health", "sign"];

export const hasContacts = ({ values }: HealthForm): boolean =>
	!!(values.emergency_contact_name && values.emergency_contact_phone);

export const getPath = (isShort: boolean): StepName[] => (isShort ? SHORT : STEPS);

/** Where a family goes on: the first step in which an answer is missing. */
export function getFirstOpen(form: HealthForm, isShort: boolean): StepName {
	if (form.confirmed_on) return "food";
	const open = getPath(isShort).find((step) => {
		const questions = getQuestions(step, form, isShort, false);
		return Object.keys(getProblems(questions, form.values, form.medications)).length;
	});
	if (open !== "contacts") return open || "sign";
	// The step before it may stay empty, so it can still be ahead.
	const isSeen = getQuestions("doctor", form, isShort, false).some(
		({ fieldname }) => form.values[fieldname]
	);
	return isSeen ? "contacts" : "doctor";
}

/** The step in which the field *name* is, for a form that the server does not take yet. */
export function getStepOf(name: string, form: HealthForm): StepName | undefined {
	return STEPS.find((step) =>
		getQuestions(step, form, false, false).some((question) => question.fieldname === name)
	);
}
