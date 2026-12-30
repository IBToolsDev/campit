// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { ref, shallowRef } from "vue";

import { post, Refusal } from "@/api";
import { fromField } from "@/dates";
import { __ } from "@/translate";

import { getPassMoment, type FirstDose } from "./nurse";

/** One question to the nurse, with one field for the answer. */
export interface Question {
	kind: "yes" | "number" | "text" | "moment" | "choice";
	/** The heading of the sheet. */
	title: string;
	/** What helps to answer. */
	text?: string;
	/** The name of the field. */
	label?: string;
	value?: string;
	choices?: { value: string; label: string }[];
	/** The button. */
	action?: string;
}

/** A question on the screen. Without a value the nurse went back. */
export interface Asked extends Question {
	answer: (value?: string) => void;
}

/** What the camp asks before it writes something down, by the word in `asks`: the name of the answer in the next
 * try, and the question around the sentence of the camp. */
const QUESTIONS: Record<string, [string, Question]> = {
	early: ["confirmed", { kind: "yes", title: __("Too early?"), action: __("Yes, Given") }],
	before_arrival: ["confirmed", { kind: "yes", title: __("Given at camp?"), action: __("Yes, Given") }],
	same: ["confirmed", { kind: "yes", title: __("Twice?"), action: __("Yes, Add It") }],
	count: [
		"new_count",
		{
			kind: "number",
			title: __("Count Again"),
			label: __("Count before this dose"),
		},
	],
	most: ["why_more", { kind: "text", title: __("One more dose?"), label: __("Why?") }],
	reason: ["reason", { kind: "text", title: __("Another number"), label: __("Why?") }],
	given_on: ["given_on", { kind: "moment", title: __("Given"), label: __("When?") }],
	first_dose: ["first_dose_on", { kind: "choice", title: __("First dose at camp"), label: __("When?") }],
};

export const getFirstDoses = (doses: FirstDose[]): { value: string; label: string }[] =>
	doses.map((dose) => ({
		value: dose.first_dose_on,
		label: getPassMoment(dose, dose.first_dose_on),
	}));

/** Ask the nurse something in <AskSheet :asked="asked" />, and send changes that the camp can have a question about.
 * An answer that never comes leaves everything as it was. */
export function useAsk() {
	const asked = shallowRef<Asked>();
	/** Whether a change is on its way. Not while the nurse thinks about a question. */
	const isSending = ref(false);

	const ask = (question: Question): Promise<string | undefined> =>
		new Promise((resolve) => {
			asked.value = {
				...question,
				answer: (value) => {
					asked.value = undefined;
					resolve(value);
				},
			};
		});

	/** Send *change*, and once more with each answer that the camp asks for. False when the nurse went back. */
	async function send<T>(method: string, change: Record<string, unknown>): Promise<T | false> {
		for (;;) {
			isSending.value = true;
			try {
				return await post<T>(method, change);
			} catch (error) {
				isSending.value = false;
				const known = error instanceof Refusal && QUESTIONS[error.answer.asks];
				if (!known) throw error;
				const [field, question] = known;
				const doses: FirstDose[] = error.answer.first_doses ?? [];
				const value = await ask({
					...question,
					text: error.message,
					choices: getFirstDoses(doses),
					value: doses.find((dose) => dose.is_next)?.first_dose_on,
				});
				if (value === undefined) return false;
				const given = question.kind === "moment" ? fromField(value) : value;
				change = { ...change, [field]: question.kind === "yes" || given };
			} finally {
				isSending.value = false;
			}
		}
	}

	return { asked, isSending, ask, send };
}
