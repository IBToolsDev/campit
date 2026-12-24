// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { reactive, watch } from "vue";

import type { Answers } from "@/forms/rule";

export interface Referee {
	name: string;
	email: string;
	relationship: string;
}

interface Draft {
	/** Who writes it. Another user of the same tab starts with an empty one. */
	owner: string | null;
	answers: Answers;
	referees: Referee[];
}

/** Kept in the tab until it is sent, so that Back, a reload or a new sign-in loses nothing. */
const PLACE = "campit:serve";

const getEmpty = (): Draft => ({ owner: null, answers: {}, referees: [] });

export const draft = reactive<Draft>({
	...getEmpty(),
	...JSON.parse(sessionStorage.getItem(PLACE) || "{}"),
});

watch(draft, () => sessionStorage.setItem(PLACE, JSON.stringify(draft)), { deep: true, flush: "sync" });

export function emptyDraft(): void {
	Object.assign(draft, getEmpty());
}

/** Bring the draft in step with who is signed in and with how many referees the camp asks for. */
export function openDraft(person: string, references_needed: number): void {
	if (draft.owner !== person) emptyDraft();
	draft.owner = person;
	while (draft.referees.length < references_needed)
		draft.referees.push({ name: "", email: "", relationship: "" });
	draft.referees.length = references_needed;
}
