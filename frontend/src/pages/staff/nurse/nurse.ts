// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Medicine } from "@/pages/health/types";
import { formatMoment, formatTime } from "@/dates";
import { __ } from "@/translate";

import type { Allergies } from "../allergies";

/** What a nurse must see before she gives anyone anything (describe_people in campit/cmp_health/campers.py). */
export interface Camper extends Allergies {
	person: string;
	name: string;
	age: number | null;
	photo: string | null;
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
	/** When the camper came, if Campit has them here only since after this pass. */
	came_on: string | null;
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

type Named = Pick<Label, "medication_name" | "dose">;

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
	/** Whether a medicine waits for an answer of the nurse, as Med Pass counts it. */
	has_to_accept: boolean;
	/** What the camp still has from the camp week before. */
	to_take_over: Named[];
	/** What the family changed or removed since, so that nobody can take it over. */
	changed: Named[];
	/** Not at a day camp without a start time, where a dose shows only when the camper is here at its time. */
	has_hours: boolean;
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

/** "Cetirizine, 1 tablet; Ibuprofen, 200 mg". */
export const listNames = (medicines: Named[]): string =>
	medicines.map(({ medication_name, dose }) => [medication_name, dose].filter(Boolean).join(", ")).join("; ");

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
