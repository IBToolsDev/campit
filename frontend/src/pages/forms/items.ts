// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Item } from "./types";

/** What someone has to fill in now. The camp itself does a staff check, and what opens later can wait. */
function getToFill(items: Item[]): Item[] {
	return items.filter((item) => item.state !== "Done" && item.kind !== "Check" && !item.opens_on);
}

/** How many of *items* the user can do now. */
export function countOpen(items: Item[]): number {
	return getToFill(items).filter((item) => item.opens).length;
}

/** Whether only a parent or guardian can fill in what is left. */
export function needsParent(items: Item[]): boolean {
	return getToFill(items).length > 0 && !countOpen(items);
}

/** Whether the camp wants to talk with someone about a staff check. */
export function needsCall(items: Item[]): boolean {
	return items.some((item) => item.state === "Call the Camp");
}
