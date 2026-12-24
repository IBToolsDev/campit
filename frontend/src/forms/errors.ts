// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "@/translate";

import { getMissing, type Answers, type Question } from "./rule";

/** The errors that the screen can show before it asks the server, by answer name. */
export function getErrors(questions: Question[], answers: Answers): Record<string, string> {
	const message = __("Please answer this question.");
	return Object.fromEntries(getMissing(questions, answers).map((name) => [name, message]));
}
