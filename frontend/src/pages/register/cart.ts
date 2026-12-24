// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { reactive, ref, watch } from "vue";

import type { Sent } from "@/api";
import { getOpen, type LastAnswers } from "@/forms/lastTime";
import { getSent, type Answers } from "@/forms/rule";

import { canJoin, type Again, type Register, type Registration, type Session } from "./types";

/** One person in one session. */
export interface Line {
	attendee: string;
	session: string;
	selection: string | null;
	/** The extras that the family ticked. */
	items: string[];
}

interface Cart {
	/** Who fills it. Another user of the same tab starts with an empty one. */
	owner: string | null;
	/** The session that the family came for, from the address. */
	wanted: string | null;
	join_code: string | null;
	/** It began with Register Again. */
	again: boolean;
	people: string[];
	lines: Line[];
	/** By person and form: sessions with the same form ask its questions once. */
	answers: Record<string, Record<string, Answers>>;
	roommates: Record<string, string>;
	/** Whose questions the family has looked at. */
	opened: string[];
	/** Only when families pay for camp. */
	discount_code: string | null;
	pay: "Deposit" | "Full";
	/** What the family asks the camp for, as it typed it. */
	aid: { amount: string; reason: string } | null;
	/** The order that went to the server last: sent twice, it registers nobody twice. */
	sent: Sent | null;
	/** The answer to the order, while Done shows it. */
	registrations: Registration[] | null;
}

type Form = NonNullable<Session["question_set"]>;

/** What the server refused about one line. */
export interface LineRefusal {
	attendee: string;
	session: string;
	message: string;
	/** By question. */
	answers: Record<string, string>;
	/** The extra that has too few left. */
	item?: string;
}

/** Whether the family mends it with the questions of the person, and not with the choice of the week. */
export const isAboutQuestions = (refusal: LineRefusal): boolean =>
	!!(refusal.item || Object.keys(refusal.answers).length);

/** Kept in the tab, so that Back, a reload or a new sign-in loses nothing. */
const PLACE = "campit:register";

const getEmpty = (): Cart => ({
	owner: null,
	wanted: null,
	join_code: null,
	again: false,
	people: [],
	lines: [],
	answers: {},
	roommates: {},
	opened: [],
	discount_code: null,
	pay: "Deposit",
	aid: null,
	sent: null,
	registrations: null,
});

export const cart = reactive<Cart>({
	...getEmpty(),
	...JSON.parse(sessionStorage.getItem(PLACE) || "{}"),
});
export const refusals = ref<LineRefusal[]>([]);

watch(cart, () => sessionStorage.setItem(PLACE, JSON.stringify(cart)), { deep: true, flush: "sync" });

export function emptyCart(): void {
	Object.assign(cart, getEmpty());
	refusals.value = [];
}

/** The order is in: only its answer stays, for as long as Done shows it. */
export function endCart(): void {
	const { owner, registrations } = cart;
	Object.assign(cart, getEmpty(), { owner, registrations });
}

/** Bring the cart in step with what the server says now: a session can fill up or close in the meantime. */
export function openCart(register: Register): void {
	if (cart.owner && cart.owner !== register.person) emptyCart();
	cart.owner = register.person;

	const known = [...register.children, ...register.people].map((person) => person.name);
	cart.people = cart.people.filter((person) => known.includes(person));
	cart.lines = cart.lines.filter(
		(line) =>
			cart.people.includes(line.attendee) && canJoin(register.choices[line.attendee]?.[line.session]),
	);
}

/** Tick whom the family can register again, and fill in what it answered last time. A cart that it has begun stays. */
export function startAgain(register: Register): void {
	const again = Object.entries(register.again || {});
	if (cart.people.length || !again.length) return;
	cart.again = true;
	for (const [person, { answers }] of again) {
		cart.answers[person] = Object.fromEntries(
			Object.entries(answers).map(([form, last]) => [form, { ...last.answers }]),
		);
		setPerson(register, person, true);
	}
}

/** What the camp knows of *person* from last season, in a cart of Register Again. */
export const getAgain = (register: Register, person: string): Again | undefined =>
	cart.again ? register.again?.[person] : undefined;

export const getLast = (register: Register, person: string, form: string): LastAnswers | undefined =>
	getAgain(register, person)?.answers[form];

export const getLine = (person: string, session: string): Line | undefined =>
	cart.lines.find((line) => line.attendee === person && line.session === session);

export function setPerson(register: Register, person: string, isGoing: boolean): void {
	cart.people = cart.people.filter((name) => name !== person);
	if (isGoing) cart.people.push(person);
	else cart.lines = cart.lines.filter((line) => line.attendee !== person);
	if (!isGoing) return;
	if (cart.wanted && canJoin(register.choices[person]?.[cart.wanted]))
		return setSession(register, person, cart.wanted, true);
	for (const { session, selection } of getAgain(register, person)?.weeks || []) {
		setSession(register, person, session, true);
		getLine(person, session)!.selection = selection;
	}
}

export function setSession(register: Register, person: string, session: string, isGoing: boolean): void {
	refusals.value = refusals.value.filter((refusal) => refusal.attendee !== person);
	cart.lines = cart.lines.filter((line) => line.attendee !== person || line.session !== session);
	if (!isGoing) return;
	const { selections, preselect = null } = register.choices[person][session];
	const selection = selections.length === 1 ? selections[0] : preselect;
	cart.lines.push({ attendee: person, session, selection, items: [] });
}

/** The lines in the order in which the family reads them: person by person, the first week first. */
export function getLines(register: Register): (Line & { place: Session })[] {
	return cart.people.flatMap((person) =>
		register.sessions
			.map((place) => ({ place, line: getLine(person, place.name) }))
			.filter(({ line }) => line)
			.map(({ place, line }) => ({ ...line!, place })),
	);
}

/** Whoever goes home each day needs no cabin, and a family camp places each household together. */
export const asksRoommate = (session: Session): boolean =>
	!["Day", "Day Camp Week", "Family Camp"].includes(session.session_type);

/** The people with something to answer: questions, extras, or whom they want to share a cabin with. */
export function getPeopleWithQuestions(register: Register): string[] {
	const people = getLines(register)
		.filter(({ place }) => place.question_set?.questions.length || place.items.length || asksRoommate(place))
		.map((line) => line.attendee);
	return [...new Set(people)];
}

/** The forms of the camp weeks of *person*. Weeks with the same form ask its questions once. */
export function getForms(register: Register, person: string): Form[] {
	const forms = getLines(register)
		.filter(({ attendee }) => attendee === person)
		.flatMap(({ place }) => (place.question_set?.questions.length ? [place.question_set] : []));
	return forms.filter((form, index) => forms.findIndex(({ name }) => name === form.name) === index);
}

/** Whether the camp has every answer of *person* from last time, so that Review alone shows them. */
export const isAnswered = (register: Register, person: string): boolean =>
	!!getAgain(register, person) &&
	getForms(register, person).every(
		({ name, questions }) =>
			!getOpen(questions, cart.answers[person]?.[name] || {}, getLast(register, person, name)).length,
	);

/** The lines as campit.orders.place_order() takes them. */
export function getOrderLines(register: Register) {
	return getLines(register).map(({ place, attendee, session, selection, items }) => {
		const form = place.question_set;
		const answers = form ? cart.answers[attendee]?.[form.name] : undefined;
		return {
			attendee,
			session,
			selection,
			answers: form ? getSent(form.questions, answers || {}) : {},
			items: Object.fromEntries(items.map((item) => [item, 1])),
			roommate_request: (asksRoommate(place) && cart.roommates[attendee]?.trim()) || null,
		};
	});
}
