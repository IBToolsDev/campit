// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { onBeforeUnmount } from "vue";

import { post, useRead } from "@/api";
import { formatDay, getToday } from "@/dates";
import { __ } from "@/translate";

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
	place: "here" | "health_center" | "left" | "not_here";
}

/** Someone in a list: a name with a photo. */
export interface Face {
	registration: string;
	person: string;
	first_name: string;
	last_name: string;
	has_photo: boolean;
}

/** What the family said, as campit/cmp_health/flags.py lets the staff read it. */
interface Words {
	allergies: string | null;
	food_allergies: string | null;
	allergy_severity: "Mild" | "Moderate" | "Severe" | null;
	needs_epinephrine: boolean | null;
	diet: string | null;
}

export interface Flags extends Words {
	is_confirmed: boolean;
	is_reviewed: boolean;
	has_allergies: boolean | null;
	/** The last value that a nurse read, of each one that the family changed since. */
	before_change: Partial<Words>;
	staff_note: string | null;
	staff_activity_limits: string | null;
	ask_nurse: boolean;
}

export const getName = (of: Face): string => `${of.first_name} ${of.last_name}`;

export const getPhoto = (of: Face): string | undefined =>
	of.has_photo
		? `/api/method/campit.staff_app.get_camper_photo?person=${encodeURIComponent(of.person)}`
		: undefined;

/** The own campers. It asks again when the phone comes out of a pocket, because they come and go. */
export function useCabin() {
	const cabin = useRead<Cabin>("campit.cabin_life.get_cabin");
	const comeBack = () => document.hidden || cabin.reload();
	document.addEventListener("visibilitychange", comeBack);
	onBeforeUnmount(() => document.removeEventListener("visibilitychange", comeBack));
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

export const PLACES: Record<Exclude<Camper["place"], "here">, Mark> = {
	health_center: { label: __("In the health center"), icon: "lucide-heart-pulse", ink: AMBER },
	left: { label: __("Has left"), icon: "lucide-log-out", ink: GRAY },
	not_here: { label: __("Not here yet"), icon: "lucide-hourglass", ink: GRAY },
};

/** Also when the family took it out since a nurse read it, until she reads it again. */
export const needsEpinephrine = ({ needs_epinephrine, before_change }: Flags): boolean =>
	!!(needs_epinephrine || before_change.needs_epinephrine);

export const hasAllergy = ({ before_change, ...now }: Flags): boolean =>
	!!now.has_allergies ||
	[now, before_change].some((words) => words.allergies || words.food_allergies);

/** What a counselor must know at a glance, the most urgent first. The card of the camper has the rest. */
export function getMarks({ flags, place, birthday, swim_level, photo_permission }: Camper): Mark[] {
	const isSevere = [flags, flags.before_change].some((words) => words.allergy_severity === "Severe");
	const isKnown = flags.is_confirmed && flags.has_allergies !== null;
	return [
		place !== "here" && PLACES[place],
		needsEpinephrine(flags) && { label: __("Epinephrine"), icon: "lucide-syringe", ink: RED },
		hasAllergy(flags)
			? {
					label: isSevere ? __("Severe allergy") : __("Allergy"),
					icon: "lucide-triangle-alert",
					ink: isSevere ? RED : AMBER,
			  }
			: !isKnown && { label: __("Allergies not known"), icon: "lucide-circle-help", ink: AMBER },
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
