// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { computed, onScopeDispose, ref, shallowRef } from "vue";

import { post, useKey, useRead } from "@/api";

import { staff, weeks } from "../staff";
import type { Stopped } from "./types";

/** How long somebody stops typing before the gate searches, in ms. */
const PAUSE = 300;
/** What the server needs to search: gate_search.py. A day code has four signs. */
const FEWEST_LETTERS = 2;
const FEWEST_DIGITS = 4;

type Question = { search?: string; pass_key?: string };

/** The search of the gate. It holds nobody after the tab closes, and nothing of it is kept on the phone. */
export function useSearch<T>(method: string) {
	const typed = ref("");
	/** What the cards on the screen answer. After a tap they stay, and the field is empty for the next family. */
	const question = shallowRef<Question>({});
	const found = useRead<T>(method, () => question.value);
	let timer = 0;

	function ask(next: Question) {
		window.clearTimeout(timer);
		question.value = next;
		return found.reload();
	}

	/** Search now for what is typed, or show the first page of the tab when the field is empty. */
	const askTyped = () => ask(typed.value.trim() ? { search: typed.value.trim() } : {});

	function type(text: string) {
		// The field says the same once more when the cursor leaves it.
		if (text === typed.value) return;
		typed.value = text;
		window.clearTimeout(timer);
		timer = window.setTimeout(askTyped, PAUSE);
	}

	function askFor(next: Question) {
		typed.value = next.search ?? "";
		return ask(next);
	}

	onScopeDispose(() => window.clearTimeout(timer));

	return {
		typed,
		found,
		type,
		askTyped,
		askFor,
		/** Whether the tab shows its first page, and no answer to a search. */
		isFirst: computed(() => !question.value.search && !question.value.pass_key),
		/** Whether the server needs more signs than these. */
		isTooShort: computed(() => {
			const { search } = question.value;
			if (!search) return false;
			return /\p{L}/u.test(search)
				? search.replace(/[^\p{L}\p{N}]/gu, "").length < FEWEST_LETTERS
				: search.replace(/\D/g, "").length < FEWEST_DIGITS;
		}),
		/** Ready for the next family. */
		clear() {
			window.clearTimeout(timer);
			typed.value = "";
		},
	};
}

export type Search<T = unknown> = ReturnType<typeof useSearch<T>>;

/** A Camp Manager goes on where the gate has to stop, on their own phone. The server checks it again. */
export const isManager = computed(() => staff.data!.jobs.includes("Director"));

/** Whether a card has to say to which camp week someone belongs. */
export const hasSeveralWeeks = computed(() => weeks.value.length > 1);

const DAY_CAMPS = ["Day Camp Week", "Day"];

/** Whether the campers of *session* sleep at camp, where someone without a cabin has no bed yet. */
export function hasNights(session: string): boolean {
	const week = weeks.value.find((one) => one.name === session);
	return !!week && week.start_date !== week.end_date && !DAY_CAMPS.includes(week.session_type);
}

const list = new Intl.ListFormat(document.documentElement.lang);

/** "Ben, Mia and Ada" */
export const joinNames = (names: string[]): string => list.format(names);

interface CheckedIn {
	arrived: { registration: string; check_in: string; name: string; code: string | null }[];
	stopped: Stopped[];
}

/** Check people in. A second try after an answer that got lost has the same key, so that it makes no second stay. */
export function useCheckIn() {
	const getKey = useKey();
	/** After an answer, the same people can come in again, such as after an Undo. */
	let round = 0;
	return async (registrations: string[], reason?: string): Promise<CheckedIn> => {
		const change = { registrations, override_reason: reason };
		const answer = await post<CheckedIn>("campit.arrive.check_in", {
			...change,
			client_key: getKey({ ...change, round }),
		});
		round += 1;
		return answer;
	};
}
