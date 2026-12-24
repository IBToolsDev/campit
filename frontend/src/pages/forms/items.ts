// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Item } from "./types";

/** What someone still has to fill in. The camp itself does a staff check. */
function getToFill(items: Item[]): Item[] {
	return items.filter((item) => item.state !== "Done" && item.kind !== "Check");
}

/** How many of *items* the user can do now. */
export function countOpen(items: Item[]): number {
	return getToFill(items).filter((item) => item.opens).length;
}

/** Whether only a parent or guardian can fill in what is left. */
export function needsParent(items: Item[]): boolean {
	return getToFill(items).length > 0 && !countOpen(items);
}
