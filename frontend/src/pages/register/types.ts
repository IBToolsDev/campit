// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { LastAnswers } from "@/forms/lastTime";
import type { Question } from "@/forms/rule";
import type { Due } from "@/money";
import { __ } from "@/translate";

import type { Grade } from "../family/types";

/** What campit.register.get_register() answers (campit/register.py). */
export interface Register {
	/** This user. */
	person: string;
	household: string | null;
	/** What a new child is probably called. */
	last_name: string | null;
	/** The children that this user may register. */
	children: Person[];
	/** The adults: this user, when a session takes adults. */
	people: Person[];
	sessions: Session[];
	choices: Record<string, Record<string, Choice>>;
	/** Whether this user may add a child to the household. */
	can_add_child: boolean;
	/** For a new child. */
	grades: Grade[];
	/** The camp's word for a cabin. */
	cabin_label: string;
	give_url: string | null;
	/** The group whose code the family has. Its places count as free in the choices. When it `pays`, the family
	 * owes nothing for the camp week of the group. */
	group: {
		join_code: string;
		organization: string;
		session: string;
		/** Whether its leader takes the campers home. */
		travels_together: boolean;
		pays?: boolean;
	} | null;
	/** By person: whom the family can register again after last season. Only when it asked for this. */
	again?: Record<string, Again>;
	/** Why the camp week that the family came for takes no registrations now, or the code of a group does not work. */
	notice: string | null;
}

/** What campit.register_again proposes for someone who was at camp last season. */
export interface Again {
	/** The camp weeks that stand ready to tick. */
	weeks: { session: string; selection: string | null }[];
	/** The group of last season. Its code is over. */
	came_with: string | null;
	/** What the family answered last time, by form. */
	answers: Record<string, LastAnswers>;
}

/** What each step gets from Register.vue. */
export interface Step {
	register: Register;
	/** Whose questions these are. */
	person: string;
	step: number;
	steps: number;
	back?: string;
	next: string;
	reload: () => Promise<unknown>;
}

export interface Person {
	name: string;
	first_name: string;
	full_name: string;
	grade: string | null;
	age: number | null;
	photo: string | null;
}

export interface Session {
	name: string;
	title: string;
	session_type: string;
	start_date: string;
	end_date: string;
	start_time: string | null;
	end_time: string | null;
	/** When it starts and ends, to compare two of them. */
	starts: string;
	ends: string;
	description: string | null;
	/** A `price` is there only when families pay for camp. */
	selections: { selection: string; description: string | null; price?: number }[];
	items: {
		item: string;
		description: string | null;
		is_limited: boolean;
		left: number | null;
		price?: number;
	}[];
	question_set: { name: string; title: string; description: string | null; questions: Question[] } | null;
	needs_approval: boolean;
	confirmation_text: string | null;
}

export type State = "Open" | "Few left" | "Waitlist" | "Registered" | "Not eligible";

/** What one person can do about one session. */
export interface Choice {
	state: State;
	/** Why not, in a sentence. */
	reason: string | null;
	/** Of the registration, when the state is Registered. */
	status?: Status;
	/** Not eligible only because of another camp week on these days. */
	is_clash?: boolean;
	/** What this person can come as. Empty when the session has no selections. */
	selections: string[];
	/** Those of them that have no place left. */
	full_selections: string[];
	needs_approval: boolean;
	/** Which of the selections stands chosen at first, such as Adult in a family camp. */
	preselect?: string;
}

export type Status = "Pending" | "Confirmed" | "Waitlisted" | "Cancelled";

/** A registration in the answer of campit.orders.place_order(). */
export interface Registration {
	name: string;
	attendee: string;
	attendee_name: string;
	session: string;
	session_title: string;
	start_date: string;
	end_date: string;
	selection: string | null;
	status: Status;
}

/** The answer of campit.orders.place_order(). */
export interface Order {
	order_key: string;
	registrations: Registration[];
	/** What waits for a card. Only when families pay for camp. */
	payment?: string | null;
}

/** A registration in an order that is in: campit.account_page.get_placed_order(). */
export interface PlacedRegistration extends Omit<Registration, "session" | "selection"> {
	/** The end of the time to pay. */
	hold_expires_on: string | null;
	/** What the camp says about a week that is sure, such as what to bring. */
	confirmation_text: string | null;
	/** Who pays instead of the family. */
	sponsor: string | null;
}

export interface PlacedOrder extends Due {
	registrations: PlacedRegistration[];
	paid: number;
	still_to_pay: number;
	/** What the family can pay here. The name is only there when it waits for a card already. */
	payment: { name: string | null; amount: number } | null;
	/** Whether a place is held only while the family pays. One with days to pay stays. */
	can_give_up: boolean;
	/** The bank has taken the money, and the camp has not counted it yet. */
	is_on_its_way: boolean;
	is_refund_due: boolean;
	has_account: boolean;
	can_pay_online: boolean;
	give_url: string | null;
}

/** What the server refused about one line of the cart. */
export interface LineError {
	line: number;
	message: string;
	/** By question. */
	answers: Record<string, string>;
}

export const canJoin = (choice?: Choice): boolean =>
	!!choice && ["Open", "Few left", "Waitlist"].includes(choice.state);

/** Whether the group with which the family comes pays for this session. */
export const isPaidByGroup = ({ group }: Register, session: string): boolean =>
	!!group?.pays && group.session === session;

export const getRoommateQuestion = (register: Register, person: string, name: string): string =>
	person === register.person
		? __("{0}: whom would you like to be with?", [register.cabin_label])
		: __("{0}: whom would {1} like to be with?", [register.cabin_label, name]);

/** The grade of a child, or else the age. */
export function getAbout(person: Person): string {
	if (person.grade) return __(person.grade);
	return person.age === null ? "" : __("{0} years old", [person.age]);
}
