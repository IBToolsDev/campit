// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { FrappeResponseError, useCall } from "frappe-ui";

import { noteConnection } from "./connection";
import { openAgain } from "./router";
import { __ } from "./translate";

/** The words of a message, which Frappe sends as HTML. */
export const getPlainText = (html: string): string =>
	new DOMParser().parseFromString(html, "text/html").body.textContent!;

/** What the server said, without the type that Frappe puts in front, or a plain sentence when nothing came. */
export function getErrorText(error: unknown): string {
	if (error instanceof Refusal && error.message) return error.message;
	if (error instanceof FrappeResponseError)
		return getPlainText(error.message.replace(`${error.type}: `, ""));
	return __("This did not work. Check your internet connection, and try again.");
}

/** Whether the session is over, or someone signed out in another tab. */
export const isSignedOut = (): boolean => !/(^|; )user_id=(?!Guest)/.test(document.cookie);

type Params = Record<string, string | null | undefined> | undefined;

/** Read from the server at once. New data takes the place of the old. When a later read gets no answer, the old data
 * stays, and when the server refuses it, the old data goes. Each reload() asks *params* anew when it is a function. */
export function useRead<T>(method: string, params?: Params | (() => Params)) {
	return useCall<T, Params>({
		url: `/api/v2/method/${method}`,
		method: "GET",
		params,
		staleOnError: true,
		onSuccess: () => noteConnection(true),
		onError: (error) => {
			noteConnection(error instanceof FrappeResponseError);
			// The app loads again into the sign-in page, which leads back here.
			if (isSignedOut()) openAgain();
		},
	});
}

/** A change on the server, which submit() sends. */
export function useChange<T, P extends Record<string, unknown>>(method: string) {
	return useCall<T, P>({ url: `/api/v2/method/${method}`, method: "POST", immediate: false });
}

/** The camp refused a change. *answer* is all that it sent, such as answer_errors. */
export class Refusal extends Error {
	constructor(sentence: string, readonly answer: Record<string, any> = {}) {
		super(sentence);
	}
}

/** How long a change may take, in ms. A photo needs longer on a slow connection. */
const LONGEST = 30_000;
const LONGEST_WITH_FILE = 120_000;

/** Send a change, and get more than useChange() gives: a Refusal with the whole answer, or any other Error when
 * the connection was lost and the change may have been made. Nothing of it is kept in the browser. */
export async function post<T>(method: string, change: Record<string, unknown> | FormData): Promise<T> {
	const isFile = change instanceof FormData;
	const response = await fetch(`/api/v2/method/${method}`, {
		method: "POST",
		headers: {
			Accept: "application/json",
			"X-Frappe-CSRF-Token": window.csrf_token || "",
			...(isFile ? {} : { "Content-Type": "application/json" }),
		},
		body: isFile ? change : JSON.stringify(change),
		signal: AbortSignal.timeout(isFile ? LONGEST_WITH_FILE : LONGEST),
	}).catch((error) => {
		noteConnection(false);
		throw error;
	});
	noteConnection(true);
	// 502 to 504 come from the server in front of Campit, which may have done its work.
	if (response.status > 500) throw new Error();
	if (response.status === 413)
		throw new Refusal(__("This file is too large. Add a photo of the page."));
	const answer = await response.json();
	if (response.ok) return answer.data;
	if (isSignedOut())
		throw new Refusal(__("You are signed out. Load this page again, and sign in."));
	throw new Refusal(getPlainText(answer.errors?.[0]?.message || ""), answer);
}

/** What was sent last, and its key. */
export interface Sent {
	text: string;
	key: string;
}

/** Gives each thing to send a key, and the same thing the same key, so that a second try makes nothing new. *place*
 * remembers it, and can be one that outlives a reload. The key is five numbers that nobody can guess:
 * crypto.randomUUID() is missing on a site without https. */
export function useKey(place: { sent: Sent | null } = { sent: null }): (change: unknown) => string {
	return (change) => {
		const text = JSON.stringify(change);
		if (place.sent?.text !== text)
			place.sent = { text, key: crypto.getRandomValues(new Uint32Array(5)).join("-") };
		return place.sent.key;
	};
}
