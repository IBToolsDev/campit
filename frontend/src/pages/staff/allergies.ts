// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** The words of a family about allergies. */
interface Words {
	allergies: string | null;
	food_allergies: string | null;
	allergy_severity: "Mild" | "Moderate" | "Severe" | null;
	needs_epinephrine: boolean | null;
}

/** What a counselor and a nurse read about the allergies of a camper (campit/cmp_health/flags.py). */
export interface Allergies<More = object> extends Words {
	/** Whether the family finished the health form. Without it, no allergies means that nobody answered. */
	is_confirmed: boolean;
	has_allergies: boolean | null;
	/** What a nurse read last, of each answer that the family changed since. It counts until she reads the new one. */
	before_change: Partial<Words & More>;
}

export const needsEpinephrine = ({ needs_epinephrine, before_change }: Allergies): boolean =>
	!!(needs_epinephrine || before_change.needs_epinephrine);

export const isSevere = ({ allergy_severity, before_change }: Allergies): boolean =>
	[allergy_severity, before_change.allergy_severity].includes("Severe");

export const hasAllergy = ({ before_change, ...now }: Allergies): boolean =>
	!!now.has_allergies || [now, before_change].some((words) => words.allergies || words.food_allergies);

/** Whether the family has answered for this summer. */
export const isKnown = ({ is_confirmed, has_allergies }: Allergies): boolean => is_confirmed && has_allergies !== null;
