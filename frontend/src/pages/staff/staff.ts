// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { computed, ref } from "vue";

import { useRead } from "@/api";
import { __ } from "@/translate";

/** The jobs of the staff app, as campit/cmp_staff/duty.py names them. */
export type Job = "Counselor" | "Gate" | "Nurse" | "Director";

/** A camp week in which the user does a job now. The last three are of their own place, for a Counselor alone. */
export interface Week {
	name: string;
	title: string;
	start_date: string;
	end_date: string;
	/** Whether the campers sleep at camp. */
	has_nights: boolean;
	registration: string | null;
	selection: string | null;
	cabin: string | null;
}

interface StaffApp {
	jobs: Job[];
	sessions: Partial<Record<Job, Week[]>>;
	/** What the user reads about their own staff checks. */
	message: string | null;
	/** What this camp calls a cabin. */
	cabin_label: string;
	gate_opens_on: "arrive" | "depart";
	/** What the nurse still has to finish after a camp week. */
	still_open: number;
}

export const JOBS: Record<Job, { label: string; about: string; tabs: string[] }> = {
	Counselor: {
		label: __("Counselor"),
		about: __("Your campers and the schedule"),
		tabs: ["cabin", "schedule", "report", "me"],
	},
	Gate: {
		label: __("Gate"),
		about: __("Who arrives and who goes home"),
		tabs: ["arrive", "depart", "me"],
	},
	Nurse: {
		label: __("Nurse"),
		about: __("Medicines and visits"),
		tabs: ["med-pass", "visits", "arrivals", "me"],
	},
	Director: {
		label: __("Director"),
		about: __("The whole camp today"),
		tabs: ["today", "message", "me"],
	},
};
/** Someone with several jobs and no choice yet starts with the first of these. */
const FIRST_CHOICE: Job[] = ["Director", "Nurse", "Counselor", "Gate"];

const TABS: Record<string, { label: string; icon: string }> = {
	cabin: { label: __("Cabin"), icon: "lucide-tent-tree" },
	schedule: { label: __("Schedule"), icon: "lucide-calendar-days" },
	report: { label: __("Report"), icon: "lucide-triangle-alert" },
	arrive: { label: __("Arrive"), icon: "lucide-log-in" },
	depart: { label: __("Depart"), icon: "lucide-log-out" },
	"med-pass": { label: __("Med Pass"), icon: "lucide-pill" },
	visits: { label: __("Visits"), icon: "lucide-stethoscope" },
	arrivals: { label: __("Arrivals"), icon: "lucide-luggage" },
	today: { label: __("Today"), icon: "lucide-sun" },
	message: { label: __("Message"), icon: "lucide-megaphone" },
	me: { label: __("Me"), icon: "lucide-circle-user-round" },
};

/** The jobs of the user and the camp weeks of each. It asks again while the app is open, and holds no camper. */
export const staff = useRead<StaffApp>("campit.staff_app.get_staff_app");

/** The one thing that the staff app keeps on the phone. A private window can refuse even that. */
const PLACE = "campit:job";
const chosen = ref<string | null>(null);
try {
	chosen.value = localStorage.getItem(PLACE);
} catch {
	// Then the app starts with the first choice.
}

/** The job whose tabs show, or undefined for someone without one now. */
export const job = computed<Job | undefined>(() => {
	const jobs = staff.data?.jobs ?? [];
	return jobs.find((one) => one === chosen.value) ?? FIRST_CHOICE.find((one) => jobs.includes(one));
});

export function chooseJob(next: Job): void {
	chosen.value = next;
	try {
		localStorage.setItem(PLACE, next);
	} catch {
		// Then the app forgets it with the tab.
	}
}

/** The camp weeks of the job. */
export const weeks = computed<Week[]>(() => (job.value && staff.data?.sessions[job.value]) || []);

/** The tabs of the job. */
export const tabs = computed(() =>
	(job.value ? JOBS[job.value].tabs : []).map((screen) => ({
		screen,
		route: `/staff/${screen}`,
		...TABS[screen],
		...(screen === "cabin" ? { label: staff.data!.cabin_label } : {}),
	})),
);

/** Where *job* opens. */
export const getFirstScreen = (of: Job): string =>
	`/staff/${of === "Gate" ? staff.data!.gate_opens_on : JOBS[of].tabs[0]}`;
