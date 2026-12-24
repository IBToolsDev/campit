// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { onBeforeUnmount, ref } from "vue";

import { getErrorText, useChange } from "./api";

/** Paying by card, on the page of the camp's payment provider. */
export function useCheckout() {
	const isPaying = ref(false);
	/** What went wrong, for the family. */
	const problem = ref("");
	const { submit: start } = useChange<{ url: string }, { payment: string }>("campit.checkout.start_checkout");

	/** Leave for the card page of the payment that *makePayment* gives. *back* is the page of the app that waits
	 * behind it, for the browser's Back. */
	async function checkout(makePayment: () => Promise<string>, back: string): Promise<void> {
		problem.value = "";
		isPaying.value = true;
		try {
			const { url } = (await start({ payment: await makePayment() }))!;
			window.history.replaceState(window.history.state, "", `/camp${back}`);
			// Back can show this page as it was left, with a button that still waits.
			window.addEventListener("pageshow", ({ persisted }) => persisted && window.location.reload());
			window.location.assign(url);
		} catch (error) {
			problem.value = getErrorText(error);
			isPaying.value = false;
		}
	}

	return { isPaying, problem, checkout };
}

/** While *isWaiting* for the camp to count a payment, *read* again by itself for half a minute. */
export function useLookAgain(isWaiting: () => boolean, read: () => unknown): void {
	let left = 10;
	const timer = window.setInterval(() => {
		if (!isWaiting()) return;
		read();
		if (--left <= 0) window.clearInterval(timer);
	}, 3000);
	onBeforeUnmount(() => window.clearInterval(timer));
}
