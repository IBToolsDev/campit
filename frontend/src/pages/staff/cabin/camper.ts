// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { post, useRead } from "@/api";
import { formatDay, getToday } from "@/dates";
import { __ } from "@/translate";

import { hasAllergy, isKnown, isSevere, needsEpinephrine, type Allergies } from "../allergies";
import { useFresh } from "../useFresh";

/** What campit.cabin_life.get_cabin() answers (campit/cabin_life.py). */
export interface Cabin {
	weeks: { session: string; title: string; cabin: string; campers: Camper[] }[];
	camp_phone: string | null;
}

export interface Camper extends Face {
	age: number | null;
	photo_permission: "Allowed" | "Not Allowed" | null;
	/** Their birthday, when it is in this camp week. */
	birthday: string | null;
	flags: Flags;
	/** Empty until someone tests them in this camp week. */
	swim_level: string | null;
	swim_tested_on: string | null;
	/** Nothing while nobody of the camp week was checked in, as in a camp that does not use Arrive. */
	place: "here" | "health_center" | "left" | "not_here" | null;
}

/** Someone in a list: a name with a photo. */
export interface Face {
	registration: string;
	person: string;
	first_name: string;
	last_name: string;
	has_photo: boolean;
}

/** What the staff may know about the health of a camper (campit/cmp_health/flags.py). */
export interface Flags extends Allergies<{ diet: string | null }> {
	is_reviewed: boolean;
	diet: string | null;
	staff_note: string | null;
	staff_activity_limits: string | null;
	ask_nurse: boolean;
}

export const getName = (of: Face): string => `${of.first_name} ${of.last_name}`;

export const getPhoto = (of: Face): string | undefined =>
	of.has_photo
		? `/api/method/campit.staff_app.get_camper_photo?person=${encodeURIComponent(of.person)}`
		: undefined;

/** The own campers, who come and go. */
export function useCabin() {
	const cabin = useRead<Cabin>("campit.cabin_life.get_cabin");
	useFresh(() => cabin.reload());
	return cabin;
}

export const saveSwimLevel = (registration: string, swim_level: string): Promise<null> =>
	post("campit.cabin_life.save_swim_level", { registration, swim_level });

/** A word with an icon, for StatusText. */
interface Mark {
	label: string;
	icon: string;
	ink: string;
}

const RED = "text-ink-red-8";
const AMBER = "text-ink-amber-8";
const GRAY = "text-ink-gray-7";

export const PLACES: Record<Exclude<NonNullable<Camper["place"]>, "here">, Mark> = {
	health_center: { label: __("In the health center"), icon: "lucide-heart-pulse", ink: AMBER },
	left: { label: __("Has left"), icon: "lucide-log-out", ink: GRAY },
	not_here: { label: __("Not here yet"), icon: "lucide-hourglass", ink: GRAY },
};

/** What a counselor must know at a glance, the most urgent first. The card of the camper has the rest. */
export function getMarks({ flags, place, birthday, swim_level, photo_permission }: Camper): Mark[] {
	return [
		place && place !== "here" && PLACES[place],
		needsEpinephrine(flags) && { label: __("Epinephrine"), icon: "lucide-syringe", ink: RED },
		hasAllergy(flags)
			? {
					label: isSevere(flags) ? __("Severe allergy") : __("Allergy"),
					icon: "lucide-triangle-alert",
					ink: isSevere(flags) ? RED : AMBER,
			  }
			: !isKnown(flags) && { label: __("Allergies not known"), icon: "lucide-circle-help", ink: AMBER },
		(flags.staff_activity_limits || flags.ask_nurse) && {
			label: __("Activity limits"),
			icon: "lucide-hand",
			ink: AMBER,
		},
		birthday && {
			label:
				birthday === getToday()
					? __("Birthday today")
					: __("Birthday on {0}", [formatDay(birthday)]),
			icon: "lucide-cake",
			ink: "text-accent",
		},
		{ label: __(swim_level || "Not Tested"), icon: "lucide-waves", ink: GRAY },
		photo_permission === "Not Allowed" && {
			label: __("No photos"),
			icon: "lucide-camera-off",
			ink: GRAY,
		},
	].filter(Boolean) as Mark[];
}
