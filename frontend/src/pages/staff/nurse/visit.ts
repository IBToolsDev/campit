// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "@/translate";

/** What the nurse types about a visit. */
export interface VisitValues {
	visit_on: string;
	complaint: string | null;
	assessment: string | null;
	treatment: string | null;
	vitals: string | null;
	outcome: Outcome | null;
	parent_contacted: number;
	parent_contacted_on: string | null;
	parent_contact_notes: string | null;
}

/** A visit to the health center (get_visits in campit/cmp_health/visits.py). */
export interface Visit extends VisitValues {
	visit: string;
	person: string;
	status: "Open" | "Closed";
	/** The state that the nurse has seen. */
	modified: string;
	seen_by: string;
	is_here: boolean;
	doses: { medication_name: string; given_on: string | null; status: string }[];
}

type Outcome =
	| "Returned to Activity"
	| "Rested in Health Center"
	| "Sent Home"
	| "Sent to Doctor or Hospital"
	| "Other";

export const OUTCOMES: { value: Outcome; label: string }[] = [
	{ value: "Returned to Activity", label: __("Returned to Activity") },
	{ value: "Rested in Health Center", label: __("Rested in Health Center") },
	{ value: "Sent Home", label: __("Sent Home") },
	{
		value: "Sent to Doctor or Hospital",
		label: __("Sent to Doctor or Hospital"),
	},
	{ value: "Other", label: __("Other") },
];

/** After these the camp must show that a parent knew. */
export const leavesCamp = (outcome: string | null): boolean =>
	["Sent Home", "Sent to Doctor or Hospital"].includes(outcome ?? "");
