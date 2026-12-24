// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** The answers of last time, with which a form opens (campit/cmp_camp/last_answers.py), and answers in plain words. */

import { formatDay, formatTime } from "@/dates";
import { __ } from "@/translate";

import { getMissing, getShown, getValues, isBlank, type Answer, type Answers, type Question } from "./rule";

export interface LastAnswers {
	/** Those that fit the questions of today, by answer name. */
	answers: Record<string, string>;
	/** The questions that were answered last time and have to be answered again, such as a tick. */
	open: string[];
}

/** A question with its answer, as a family reads it. */
export interface AnswerRow {
	name: string;
	label: string;
	text: string;
	isFromLastTime?: boolean;
}

/** Whether the answer to *question* is still the one of last time. */
export function isFromLastTime(question: Question, answers: Answers, last?: LastAnswers): boolean {
	const { fieldname } = question;
	if (!last || !(fieldname in last.answers)) return false;
	const [now, before] = [answers, last.answers].map((all) => getValues(question, all[fieldname]).join("\n"));
	return now === before;
}

/** The questions that keep a form from going out as it was: the required ones without an answer, and those that were
 * answered last time and are empty now. Nobody would see that a tick is gone. */
export function getOpen(questions: Question[], answers: Answers, last?: LastAnswers): Question[] {
	const missing = getMissing(questions, answers);
	return getShown(questions, answers).filter(
		(question) =>
			missing.includes(question.fieldname) ||
			(last?.open.includes(question.fieldname) && isBlank(question, answers[question.fieldname])),
	);
}

/** *questions* in two parts, for a screen that shows the answers in plain words: `kept` are those that can stay as they
 * are, and `open` those to answer now. What an answer to one of these asks next is among them too. */
export function splitOpen(
	questions: Question[],
	answers: Answers,
	last?: LastAnswers,
): { kept: Question[]; open: Question[] } {
	const asked = getOpen(questions, answers, last);
	const kept = getShown(questions, answers).filter((question) => !asked.includes(question));
	const followsKept = (question: Question) =>
		kept.some(({ fieldname }) => fieldname === question.depends_on_field);
	const open = questions
		.filter((question) => asked.includes(question) || !(kept.includes(question) || followsKept(question)))
		// The question before it is not on the same screen part, and its answer stays.
		.map((question) => (followsKept(question) ? { ...question, depends_on_field: null } : question));
	return { kept, open };
}

export const getRows = (questions: Question[], answers: Answers, last?: LastAnswers): AnswerRow[] =>
	getShown(questions, answers).map((question) => ({
		name: question.fieldname,
		label: question.label,
		text: getText(question, answers[question.fieldname]),
		isFromLastTime: isFromLastTime(question, answers, last),
	}));

function getText(question: Question, answer: Answer): string {
	const values = getValues(question, answer);
	if (!values.length) return __("No answer");
	if (question.question_type === "Check") return values[0] === "Yes" ? __("Yes") : __("No");
	if (question.question_type === "Date") return formatDay(values[0]);
	if (question.question_type === "Time") return formatTime(values[0]);
	if (question.question_type === "Attach") return __("Added");
	return values
		.map((value) => question.choices?.find((choice) => choice.value === value)?.label || value)
		.join(", ");
}
