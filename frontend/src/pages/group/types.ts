// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { STATUSES } from "@/components/StatusText.vue";

/** One who comes with the group. The leader sees no more than this. */
export interface Camper {
	attendee_name: string;
	selection: string | null;
	status: keyof typeof STATUSES;
	has_all_forms: boolean;
	missing_items: string[];
}

/** A group of the signed-in leader (campit/groups.py). */
export interface Group {
	name: string;
	organization: string;
	session_title: string;
	start_date: string;
	end_date: string;
	status: "Requested" | "Open" | "Closed";
	/** Only while families can join. */
	join_code: string | null;
	/** The day on which the free places go to other campers. */
	release_on: string;
	spots_held: number;
	spots_used: number;
	spots_free: number;
	cabin_notes: string | null;
	campers: Camper[];
	/** Only for a group that pays for its campers: all of them together. */
	account?: GroupAccount;
}

export interface GroupAccount {
	total: number;
	paid: number;
	still_to_pay: number;
	due_on: string | null;
	is_due_now: boolean;
	can_pay_online: boolean;
	/** The card is charged, and the camp has not counted it yet. */
	is_on_its_way: boolean;
}
