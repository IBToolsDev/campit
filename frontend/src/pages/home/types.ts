// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Status } from "../register/types";

/** One person in one session, as campit.home.get_home() sends it. */
export interface Card {
	registration: string;
	attendee: string;
	attendee_name: string;
	photo: string | null;
	session: string;
	session_title: string;
	start_date: string;
	end_date: string;
	status: Status;
	/** What the camp says about it, such as that it could not take the registration. */
	note: string | null;
	to_do: { label: string; route: string }[];
	/** Until the session starts, and only for a guardian or the person. */
	can_cancel: boolean;
	/** The end of the time to pay. This and the next two are there only when families pay for camp. */
	hold_expires_on?: string | null;
	/** The page on which the family pays for this place. */
	pay_at?: string | null;
	/** What becomes of the money that is paid, when the family cancels now. */
	cancelling?: { kept: number; back: number } | null;
}

/** What the household of an Adult still has to pay. */
export interface AccountLine {
	balance: number;
	credit: number;
	/** What is due next, and until when. */
	pay_now: number;
	due_on: string | null;
	/** It is due soon, and the camp takes cards. */
	asks_to_pay: boolean;
}

export interface Home {
	/** The first camp week first. The cancelled ones come last. */
	cards: Card[];
	/** Whether a camp week takes registrations now. */
	can_register: boolean;
	account?: AccountLine | null;
	cancel_reasons: { value: string; label: string }[];
}

/** What the pass shows: campit.home.get_pass(). */
export interface Pass extends Card {
	start_time: string | null;
	end_time: string | null;
	selection: string | null;
	items: string[];
	/** The code as a picture. Only a confirmed camper has one. */
	qr_code: string | null;
	cancel_reasons: Home["cancel_reasons"];
}
