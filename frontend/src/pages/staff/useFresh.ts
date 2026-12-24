// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { onBeforeUnmount } from "vue";

/** How often a page of the staff app asks again, in ms: someone else gives a dose or releases a camper meanwhile. */
const EACH = 60_000;
/** The page stays as it is for so long after a touch, in ms, or a second tap could meet another camper. */
const QUIET = 5_000;

/** Ask again while the page is open, and when the phone comes out of a pocket, but not under a finger or a sheet. */
export function useFresh(reload: () => unknown, each = EACH): void {
	let touched = 0;
	const touch = () => (touched = Date.now());
	const look = () =>
		document.hidden || Date.now() - touched < QUIET || document.querySelector("[role=dialog]") || reload();
	const timer = window.setInterval(look, each);
	document.addEventListener("pointerdown", touch, true);
	document.addEventListener("visibilitychange", look);
	onBeforeUnmount(() => {
		window.clearInterval(timer);
		document.removeEventListener("pointerdown", touch, true);
		document.removeEventListener("visibilitychange", look);
	});
}
