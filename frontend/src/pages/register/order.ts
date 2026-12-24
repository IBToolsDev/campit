// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { getPlainText, isSignedOut } from "@/api";
import { isPaid } from "@/money";
import { openAgain } from "@/router";
import { __ } from "@/translate";

import { cart, getOrderLines, refusals } from "./cart";
import type { LineError, Order, Register } from "./types";

/** In ms. After that the family hears that the connection is lost, and can send the order again. */
const LONGEST = 30_000;

/** A new order_key: five numbers that nobody can guess. crypto.randomUUID() is missing on a site without https. */
const makeKey = (): string => crypto.getRandomValues(new Uint32Array(5)).join("-");

export const LOST = isPaid
	? __("The connection was lost. Please try again: nobody is registered twice.")
	: __("The connection was lost. Tap Register now again: nobody is registered twice.");

/** Send the cart. The order when all of it is registered, else the sentence for the family, which can be empty
 * when each line has its own. When families pay for camp, *due* is the total that the family read. */
export async function placeOrder(register: Register, due?: number): Promise<Order | string> {
	const lines = getOrderLines(register);
	const money = due === undefined ? {} : getMoney();
	const text = JSON.stringify([lines, cart.join_code, money]);
	// The key names one order. A changed cart is a new order, or the server would answer with the old one.
	if (cart.order?.lines !== text) cart.order = { key: makeKey(), lines: text };
	refusals.value = [];

	const answer = await fetch("/api/v2/method/campit.orders.place_order", {
		method: "POST",
		headers: {
			Accept: "application/json",
			"Content-Type": "application/json",
			"X-Frappe-CSRF-Token": window.csrf_token || "",
		},
		body: JSON.stringify({
			cart: { lines, join_code: cart.join_code, ...money, due_shown: due },
			order_key: cart.order.key,
		}),
		signal: AbortSignal.timeout(LONGEST),
	}).catch(() => null);
	// 502 to 504 come from the server in front of Campit, which may have done its work.
	if (!answer || answer.status > 500) return LOST;
	const body = await answer.json().catch(() => null);
	if (!body) return LOST;

	if (answer.ok) return body.data;
	// The cart waits in this tab until the family has signed in again.
	if (isSignedOut() && openAgain()) return "";

	const errors: LineError[] = body.order_errors || [];
	refusals.value = errors.map(({ line, message, answers }) => {
		const { attendee, session, items } = lines[line];
		// The sentence about an extra that ran out names it.
		const item = Object.keys(items).find((name) => message.includes(name));
		return { attendee, session, message, answers, item };
	});
	if (errors.length) return "";
	const [error] = body.errors;
	return getPlainText(error.message || "") || __("This did not work. Please try again, or call the camp.");
}

/** How the family pays, as campit.orders.place_order() takes it. */
function getMoney() {
	const { discount_code, pay, aid } = cart;
	return { discount_code, pay, aid: aid && { amount: Number(aid.amount), reason: aid.reason.trim() || null } };
}
