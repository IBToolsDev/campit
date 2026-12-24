// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** Which questions of a form are asked, and which of them still need an answer. A mirror of
 * campit/cmp_camp/questions.py for the screen: the server decides. Both pass cases.json. */

export type QuestionType =
	| "Data"
	| "Small Text"
	| "Select"
	| "Check"
	| "Date"
	| "Int"
	| "Email"
	| "Phone"
	| "Attach"
	| "Multi Select"
	| "Time"
	/** Only in the health form: a Select with few choices, which all show. */
	| "Choice";

/** A question as get_questions() sends it. */
export interface Question {
	fieldname: string;
	label: string;
	question_type: QuestionType;
	is_required?: boolean | number;
	options?: string[];
	/** Those of a Choice. */
	choices?: { value: string; label: string }[];
	/** More for the line to type in, such as {maxlength: "140"}. */
	input?: Record<string, string>;
	help_text?: string | null;
	depends_on_field?: string | null;
	depends_on_value?: string | null;
}

/** By answer name: text, a tick, or the choices of a Multi Select. */
export type Answer = string | number | boolean | string[] | null | undefined;
export type Answers = Record<string, Answer>;

/** What an answer holds: Yes or No for a tick, each choice of a Multi Select, else the text. */
export function getValues(question: Question, answer: Answer): string[] {
	if (question.question_type === "Check")
		return [["1", "true", "yes"].includes(String(answer ?? "").trim().toLowerCase()) ? "Yes" : "No"];

	let items: Answer[] = [answer];
	if (question.question_type === "Multi Select")
		items = Array.isArray(answer) ? answer : String(answer ?? "").split("\n");
	return items.map((item) => String(item ?? "").trim()).filter(Boolean);
}

/** A tick that is not ticked is no answer. */
export function isBlank(question: Question, answer: Answer): boolean {
	const values = getValues(question, answer);
	return !values.length || (question.question_type === "Check" && values[0] === "No");
}

export function getShown(questions: Question[], answers: Answers): Question[] {
	return questions.filter((question) => {
		if (!question.depends_on_field) return true;
		const source = questions.find((other) => other.fieldname === question.depends_on_field);
		return (
			!!source && getValues(source, answers[source.fieldname]).includes(question.depends_on_value || "")
		);
	});
}

/** The answer names of the shown required questions that have no answer. */
export function getMissing(questions: Question[], answers: Answers): string[] {
	return getShown(questions, answers)
		.filter((question) => question.is_required && isBlank(question, answers[question.fieldname]))
		.map((question) => question.fieldname);
}

/** The answers to send: those of the shown questions only, because the server refuses the others. */
export function getSent(questions: Question[], answers: Answers): Answers {
	const names = getShown(questions, answers).map((question) => question.fieldname);
	return Object.fromEntries(names.filter((name) => name in answers).map((name) => [name, answers[name]]));
}
