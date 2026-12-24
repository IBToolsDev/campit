// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { nextTick, onBeforeUnmount } from "vue";

import type { Medicine } from "@/pages/health/types";
import { formatMoment, formatTime } from "@/dates";
import { __ } from "@/translate";

/** What a nurse must see before she gives anyone anything (describe_people in campit/cmp_health/campers.py). */
export interface Camper {
	person: string;
	name: string;
	age: number | null;
	photo: string | null;
	/** Whether the family finished the health form. Without it, no allergies means that nobody answered. */
	is_confirmed: boolean;
	has_allergies: boolean | null;
	allergies: string | null;
	food_allergies: string | null;
	allergy_severity: "Mild" | "Moderate" | "Severe" | null;
	needs_epinephrine: boolean | null;
	/** What the nurse read last, of each answer that the family changed since. */
	before_change: Partial<Record<"allergies" | "food_allergies" | "allergy_severity" | "needs_epinephrine", string>>;
}

export type Status = "Given" | "Missed" | "Refused" | "Held" | "Not Needed";

/** What somebody wrote down about a dose (describe_dose in campit/cmp_health/med_pass.py). */
export interface Recorded {
	dose: string;
	status: Status;
	given_on: string | null;
	recorded_on: string;
	/** Nobody, when Campit wrote Missed by itself. */
	by: string | null;
	why: string | null;
	is_corrected: boolean;
}

/** The answer to a tap: what stands there now, and how many are left when somebody counts them. Without the count
 * it is as before. */
export interface Answer {
	recorded: Recorded;
	count_left?: number | null;
}

/** A medicine as it stands on a card. */
export interface Label {
	medication_name: string;
	dose: string | null;
	route: string | null;
	reason: string | null;
	instructions: string | null;
}

/** One medicine at one pass of Med Pass. */
export interface Dose extends Label {
	medication: string;
	person: string;
	cabin: string | null;
	day: string;
	pass_time: string;
	label: string;
	due_on: string;
	count_left: number | null;
	count_per_dose: number | null;
	last_given: string | null;
	is_here: boolean;
	recorded: Recorded | null;
}

/** What one camper takes at a pass. */
export interface Group {
	person: string;
	doses: Dose[];
}

/** The word of a meal, or the time of any other pass: "Breakfast" or "10:30 AM". */
export const getPassName = ({ pass_time, label }: { pass_time: string; label: string }): string =>
	/^\d/.test(pass_time) ? formatTime(pass_time) : label;

/** The pass with its day and time: "Breakfast, Wed, Dec 23, 8:00 AM". */
export const getPassMoment = (one: { pass_time: string; label: string }, moment: string): string =>
	/^\d/.test(one.pass_time) ? formatMoment(moment) : __("{0}, {1}", [one.label, formatMoment(moment)]);

/** Whether nobody has said yet what happened. Campit writes Missed by itself. */
export const isWaiting = (recorded: Recorded | null): boolean => !recorded?.by;

/** A pass that can be the first one at camp. */
export interface FirstDose {
	first_dose_on: string;
	pass_time: string;
	label: string;
	is_next: boolean;
}

/** What a family writes down about a medicine. */
export type Written = Omit<Medicine, "medication" | "can_edit" | "camp_status" | "camp_week">;

/** A medicine that a family wrote down and that waits for the nurse. */
export interface Row extends Written {
	medication: string;
	modified: string;
	first_doses: FirstDose[];
}

/** A medicine that the camp has, or refused. */
export interface Copy extends Written {
	medication: string;
	status: "Accepted" | "Refused" | "Stopped" | "Returned";
	/** While it lies ahead. */
	first_dose_on: string | null;
	count_per_dose: number | null;
	count_left: number | null;
	why: string | null;
	/** What the family wrote down, when the nurse can accept it again. */
	row: Row | null;
}

/** One camper on Arrivals (get_arrivals in campit/cmp_health/arrivals.py). */
export interface Card {
	registration: string;
	person: string;
	/** The camp week. */
	event: string;
	cabin: string | null;
	is_here: boolean;
	has_left: boolean;
	/** Whether the nurse has a question for the family. */
	see_nurse: boolean;
	/** How many medicines the camp still has from the camp week before. */
	to_take_over: number;
	to_accept: Row[];
	decided: Copy[];
}

export interface Phone {
	name: string | null;
	phone: string;
}

/** The camp has it until it goes home. */
export const isKept = ({ status, self_carry }: Copy): boolean =>
	["Accepted", "Stopped"].includes(status) && !self_carry;

/** When the family wants it given. */
export const getTimes = (medicine: Written): string =>
	[
		medicine.at_breakfast && __("At breakfast"),
		medicine.at_lunch && __("At lunch"),
		medicine.at_dinner && __("At dinner"),
		medicine.at_bedtime && __("At bedtime"),
		medicine.other_time && __("At {0}", [formatTime(medicine.other_time)]),
		medicine.is_prn && __("Only when needed"),
		medicine.self_carry && __("Carried by the camper"),
	]
		.filter(Boolean)
		.join(" · ");

/** Whether each word of *search* begins a word of *name*. */
export function fits(name: string, search: string): boolean {
	const words = name.toLocaleLowerCase().split(/\s+/);
	return search
		.toLocaleLowerCase()
		.split(/\s+/)
		.every((part) => words.some((word) => word.startsWith(part)));
}

/** Lead to the first field of *form* that has an error, which can stand far above the button. */
export async function showError(form: HTMLElement | null): Promise<void> {
	await nextTick();
	form?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
}

/** How often a page of the nurse asks again, in ms: another nurse can give a dose at the same moment. */
const EACH = 60_000;
/** The page stays as it is for so long after a touch, in ms, or a second tap could meet another camper. */
const QUIET = 5_000;

/** Ask again while the page is open, and when the phone comes out of a pocket, but not under a finger. */
export function useFresh(reload: () => unknown): void {
	let touched = 0;
	const touch = () => (touched = Date.now());
	const look = () =>
		document.hidden || Date.now() - touched < QUIET || document.querySelector("[role=dialog]") || reload();
	const timer = window.setInterval(look, EACH);
	document.addEventListener("pointerdown", touch, true);
	document.addEventListener("visibilitychange", look);
	onBeforeUnmount(() => {
		window.clearInterval(timer);
		document.removeEventListener("pointerdown", touch, true);
		document.removeEventListener("visibilitychange", look);
	});
}
