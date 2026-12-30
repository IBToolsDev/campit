// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** What each card of the gate says about someone: campit.cmp_camp.gate_search.describe(). */
export interface Person {
	registration: string;
	name: string;
	first_name: string;
	photo: string | null;
	session: string;
	session_title: string;
	cabin: string | null;
	/** What a staff member does there. A camper has none. */
	position: string | null;
}

/** A household, a group that travels together, or the staff of a camp week. */
interface Card<P extends Person> {
	kind: "household" | "group" | "staff";
	key: string;
	title: string;
	people: P[];
}

/** Someone on Arrive: campit.arrive.find_arrivals(). */
export interface Arrival extends Person {
	here: {
		check_in: string;
		since: string;
		/** They are here with this camp week, and not with the one of the card. */
		other_week: string | null;
		can_undo: boolean;
	} | null;
	/** The camp week that ends for them when they arrive in this one. */
	stays_from: string | null;
	/** Why they cannot come in now. */
	why: string | null;
	/** Whether this user, a Camp Manager, can go on with a reason. */
	can_override: boolean;
	can_confirm: boolean;
	/** What the camp still needs, in the words that the gate may read. */
	missing: string[];
	nurse: string | null;
}

/** What a household owes: campit.arrive.get_card_accounts(). */
export interface Account {
	household: string;
	balance: number;
	/** When the family began to pay by card in the last hour, while that money has not come. */
	card_since: string | null;
}

export interface ArrivalCard extends Card<Arrival> {
	/** The day code of the household. */
	code: string | null;
	/** Only a Camp Manager gets it, and only while something is still to pay. */
	account?: Account;
}

export interface Arrivals {
	cards: ArrivalCard[];
	has_more: boolean;
	/** `starts_on` is there while the first day of the camp week lies ahead. */
	weeks: {
		name: string;
		title: string;
		starts_on: string | null;
		to_come: number;
		/** Campers whom the office has not confirmed. */
		to_confirm: number;
	}[];
}

export interface Waiting {
	registration: string;
	name: string;
	cabin: string | null;
}

/** Someone on Depart: campit.depart.find_departures(). */
export interface Departure extends Person {
	/** The stay that the gate ends. Someone who never came has none. */
	check_in: string | null;
	since: string | null;
	/** Their day or their camp week is over. */
	is_late: boolean;
	/** Nobody released them on an earlier day. */
	is_left_open: boolean;
	/** The last day of the camp week was before today. */
	is_over: boolean;
	left: { at: string; with: string | null; by: string } | null;
	can_undo: boolean;
	goes_alone: boolean;
	/** Who must not take this child. */
	stops: { description: string | null; photo: string | null }[];
	travels_with: string | null;
	nurse: string[];
	/** The keys of the adults who may take this child now. */
	adults: string[];
}

/** An adult who may take someone of the card home. */
export interface Adult {
	key: string;
	name: string;
	relationship: string | null;
	notes: string | null;
	photo: string | null;
}

export interface DepartureCard extends Card<Departure> {
	adults: Adult[];
	/** The leader of a group that travels together. */
	leader: string | null;
}

export interface Stay {
	check_in: string;
	name: string;
	cabin: string | null;
	session_title: string;
	since: string;
}

export interface Departures {
	cards: DepartureCard[];
	has_more: boolean;
	weeks: { name: string; title: string; here: number }[];
	late: Stay[];
	not_released: Stay[];
}

/** Someone for whom a tap changed nothing, with the reason. */
export interface Stopped {
	name: string;
	why: string;
	can_override: boolean;
	/** Whether the reason is a question, which a Camp Manager answers with a second tap. */
	asks_again?: boolean;
}
