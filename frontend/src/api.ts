// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { FrappeResponseError, useCall } from "frappe-ui";

import { openAgain } from "./router";
import { __ } from "./translate";

/** The words of a message, which Frappe sends as HTML. */
export const getPlainText = (html: string): string =>
	new DOMParser().parseFromString(html, "text/html").body.textContent!;

/** What the server said, without the type that Frappe puts in front, or a plain sentence when nothing came. */
export function getErrorText(error: unknown): string {
	if (error instanceof FrappeResponseError)
		return getPlainText(error.message.replace(`${error.type}: `, ""));
	return __("This did not work. Check your internet connection, and try again.");
}

/** Whether the session is over, or someone signed out in another tab. */
export const isSignedOut = (): boolean => !/(^|; )user_id=(?!Guest)/.test(document.cookie);

type Params = Record<string, string | null | undefined> | undefined;

/** Read from the server at once. New data takes the place of the old, which stays when a later read fails. Each
 * reload() asks *params* anew when it is a function. */
export function useRead<T>(method: string, params?: Params | (() => Params)) {
	return useCall<T, Params>({
		url: `/api/v2/method/${method}`,
		method: "GET",
		params,
		staleOnError: true,
		// The app loads again into the sign-in page, which leads back here.
		onError: () => void (isSignedOut() && openAgain()),
	});
}

/** A change on the server, which submit() sends. */
export function useChange<T, P extends Record<string, unknown>>(method: string) {
	return useCall<T, P>({ url: `/api/v2/method/${method}`, method: "POST", immediate: false });
}
