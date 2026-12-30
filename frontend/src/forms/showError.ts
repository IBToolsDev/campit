// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { nextTick } from "vue";

/** Lead to the first field of *form* that has an error, which can stand far above the button. */
export async function showError(form: HTMLElement | null): Promise<void> {
	await nextTick();
	form?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
}
