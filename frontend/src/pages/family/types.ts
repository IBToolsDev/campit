// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "@/translate";

/** What campit.family.get_family() answers (campit/family.py). */
export interface Family {
	/** Whether this user is a guardian, who changes the address and the children and adds people. */
	can_edit: boolean;
	/** Whether this user is a child, whose age and photos are up to a parent or guardian. */
	needs_guardian: boolean;
	household: Household;
	adults: Adult[];
	children: Person[];
	/** For a guardian with children. */
	pickup: PickupList | null;
	grades: Grade[];
	countries: string[];
	/** Where the camp is, for a household that has no address yet. */
	camp_country: string | null;
	messages: Messages;
	/** How to reach the camp. */
	contact: { email: string | null; phone: string | null };
}

export type Household = Record<
	| "family_name"
	| "address_line1"
	| "address_line2"
	| "city"
	| "state"
	| "pincode"
	| "country"
	| "home_church_name",
	string | null
>;

/** The lines of the address, none for a household without one. */
export function getAddress(household: Household): string[] {
	const { address_line1, address_line2, city, state, pincode, country } = household;
	const region = [state, pincode].filter(Boolean).join(" ");
	const lines = [address_line1, address_line2, [city, region].filter(Boolean).join(", ")];
	return [...lines, lines.some(Boolean) && country && __(country)].filter(Boolean) as string[];
}

/** Someone in the household. Whoever may not change them gets only their names. */
export interface Person {
	name: string;
	first_name: string;
	full_name: string;
	is_you: boolean;
	can_edit: boolean;
	last_name?: string | null;
	nickname?: string | null;
	birth_date?: string | null;
	/** Whether only the camp changes the birth date, because this person applied or serves. */
	is_birth_date_kept?: boolean;
	age?: number | null;
	gender?: string | null;
	graduation_year?: number | null;
	grade?: string | null;
	photo?: string | null;
	photo_permission?: string | null;
}

/** Who else may collect the children (campit/pickup_list.py). */
export interface PickupList {
	people: Pickup[];
	/** The names of the adults who need no entry. */
	always: string[];
	relationships: string[];
	confirmed_on: string | null;
	is_confirmed: boolean;
}

export interface Pickup {
	name: string;
	person_name: string;
	relationship: string | null;
	phone: string | null;
	/** The one child whom they may collect, or all without one. */
	camper: string | null;
	valid_until: string | null;
	photo: string | null;
}

/** How to reach an adult goes only to a guardian and to the adult. */
export interface Adult extends Person {
	is_guardian: boolean;
	primary_email?: string | null;
	primary_phone?: string | null;
	has_account?: boolean;
}

export interface Grade {
	grade: string;
	graduation_year: number;
	born_from: string;
	born_to: string;
}

export interface Messages {
	email: string | null;
	is_email_blocked: boolean;
	purposes: {
		purpose: string;
		description: string | null;
		is_on: boolean;
		is_fixed: boolean;
		/** Off without an answer, so that the invitation to the next season still comes. */
		can_refuse: boolean;
	}[];
	phone: string | null;
	texts: boolean;
	text_terms: string;
}

/** The fields of a form that differ from what is stored, where nothing, an empty text and a 0 are the same. Only
 * these go to the server, so that nobody undoes what another adult changed in the meantime. */
export function getChanges(values: Record<string, string>, stored: object): Record<string, string> {
	const before = stored as Record<string, unknown>;
	const isChanged = ([field, value]: [string, string]) => value.trim() !== String(before[field] || "");
	return Object.fromEntries(Object.entries(values).filter(isChanged));
}
