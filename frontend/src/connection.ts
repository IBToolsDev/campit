// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { ref } from "vue";

/** False while nothing reaches the camp: the phone says so, or a request got no answer. */
export const isOnline = ref(navigator.onLine);

/** How often to look whether the connection is back, in ms. */
const EACH = 10_000;
let next = 0;

/** Say whether the last request reached the camp. */
export function noteConnection(isThere: boolean): void {
	isOnline.value = isThere;
	window.clearTimeout(next);
	if (!isThere) next = window.setTimeout(look, EACH);
}

/** Any answer will do, also a refusal. */
async function look(): Promise<void> {
	const answer = await fetch("/api/method/ping", { cache: "no-store" }).catch(() => null);
	noteConnection(answer !== null);
}

window.addEventListener("online", look);
window.addEventListener("offline", () => noteConnection(false));
