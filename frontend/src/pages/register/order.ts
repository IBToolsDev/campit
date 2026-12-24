// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { isSignedOut, post, Refusal, useKey } from "@/api";
import { isPaid } from "@/money";
import { openAgain } from "@/router";
import { __ } from "@/translate";

import { cart, getOrderLines, refusals } from "./cart";
import type { LineError, Order, Register } from "./types";

/** The key names one order. A changed cart is a new order, or the server would answer with the old one. */
const getKey = useKey(cart);

export const LOST = isPaid
	? __("The connection was lost. Please try again: nobody is registered twice.")
	: __("The connection was lost. Tap Register now again: nobody is registered twice.");

/** Send the cart. The order when all of it is registered, else the sentence for the family, which can be empty
 * when each line has its own. When families pay for camp, *due* is the total that the family read. */
export async function placeOrder(register: Register, due?: number): Promise<Order | string> {
	const lines = getOrderLines(register);
	const money = due === undefined ? {} : getMoney();
	refusals.value = [];
	try {
		return await post<Order>("campit.orders.place_order", {
			cart: { lines, join_code: cart.join_code, ...money, due_shown: due },
			order_key: getKey([lines, cart.join_code, money]),
		});
	} catch (error) {
		if (!(error instanceof Refusal)) return LOST;
		// The cart waits in this tab until the family has signed in again.
		if (isSignedOut() && openAgain()) return "";
		const errors: LineError[] = error.answer.order_errors || [];
		refusals.value = errors.map(({ line, message, answers }) => {
			const { attendee, session, items } = lines[line];
			// The sentence about an extra that ran out names it.
			const item = Object.keys(items).find((name) => message.includes(name));
			return { attendee, session, message, answers, item };
		});
		if (errors.length) return "";
		return error.message || __("This did not work. Please try again, or call the camp.");
	}
}

/** How the family pays, as campit.orders.place_order() takes it. */
function getMoney() {
	const { discount_code, pay, aid } = cart;
	return { discount_code, pay, aid: aid && { amount: Number(aid.amount), reason: aid.reason.trim() || null } };
}
