// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { LastAnswers } from "@/forms/lastTime";
import type { Question } from "@/forms/rule";

/** Only a staff check waits, or keeps someone from serving. */
export type State =
	| "Missing"
	| "Expired"
	| "Needs Correction"
	| "Done"
	| "Waiting"
	| "Call the Camp";

/** One thing that someone has to do before a camp week, as campit.forms_page.get_forms() sends it. */
export interface Item {
	key: string;
	/** The deposit is there only for who sees the account that pays it. */
	kind: "Form" | "Health Form" | "Pickup" | "Check" | "Deposit";
	label: string;
	state: State;
	form: string | null;
	registration: string;
	person: string;
	session: string;
	session_title: string;
	/** What the camp wants corrected. */
	note: string | null;
	due_on: string | null;
	blocks_check_in: boolean;
	/** The page behind it, or nothing for a user who may not do it, and for one that is too early. */
	opens: "form" | "health" | "pickup" | "account" | null;
	/** The first day for something that a family does once in each season, while that day is not there yet. */
	opens_on: string | null;
}

export interface PersonForms {
	person: string;
	first_name: string;
	photo: string | null;
	items: Item[];
	ready: boolean;
	/** Someone of adult age whose parents only see how it stands. */
	signs_alone: boolean;
}

/** Someone for whom the user can send a form. */
export interface Signee {
	registration: string;
	person: string;
	first_name: string;
	photo: string | null;
	session_title: string;
	state: State;
}

/** A form or a waiver, as campit.form_page.get_form() sends it. The answers are those of last time, for a correction or
 * for a form that is due again. */
export interface Form extends LastAnswers {
	name: string;
	title: string;
	description: string | null;
	questions: Question[];
	/** The text of a waiver, as HTML. */
	body: string | null;
	version: number | null;
	requires_signature: boolean;
	/** What the camp wants corrected. */
	note: string | null;
	/** Whether it was answered for an earlier camp week, and this user may read that. */
	is_again: boolean;
	people: Signee[];
}
