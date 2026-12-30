// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Form } from "../forms/types";

/** A medicine that someone brings to camp. */
export interface Medicine {
	medication: string;
	medication_name: string;
	dose: string | null;
	route: string | null;
	reason: string | null;
	at_breakfast: number | null;
	at_lunch: number | null;
	at_dinner: number | null;
	at_bedtime: number | null;
	/** "07:30" */
	other_time: string | null;
	is_prn: number | null;
	prn_instructions: string | null;
	instructions: string | null;
	self_carry: number | null;
	/** Until the camp has it. */
	can_edit: boolean;
	/** The last answer of the nurse for a camp week that is not over. */
	camp_status: "Accepted" | "Refused" | "Stopped" | "Returned" | null;
	/** The title of that camp week. */
	camp_week: string | null;
}

export type Paper = "immunization_record" | "insurance_card";

/** campit.health_form.get_health_form() */
export interface HealthForm {
	person: { person: string; first_name: string; photo: string | null };
	/** The state of the form. Each change says which one the user has seen. */
	modified: string | null;
	values: Record<string, string | null>;
	medications: Medicine[];
	/** What the family typed before, to choose from. */
	medication_names: string[];
	/** The day on which each paper was added. */
	documents: Record<Paper, string | null>;
	/** The medicines that the camp has and may give. */
	standing_orders: string[];
	confirmed_on: string | null;
	/** Whether it was finished for an earlier season, so that the family looks at all of it on one screen. */
	is_due_again: boolean;
	waiting_for_nurse: boolean;
	/** The other children, whose contacts can be copied. */
	same_as: { person: string; first_name: string }[];
	/** The waivers to sign in the last step, each for one registration. */
	consents: (Form & { registration: string })[];
}
