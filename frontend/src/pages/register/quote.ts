// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { computed, ref } from "vue";

import { getErrorText, useChange } from "@/api";
import { formatDay } from "@/dates";
import { __ } from "@/translate";

import { cart, getOrderLines } from "./cart";
import type { Register, Status } from "./types";

/** What one line of the cart costs: campit.orders.get_quote(). */
export interface QuoteLine {
	attendee: string;
	session: string;
	/** What the line gets once nothing is left to pay today. */
	status: Status;
	price: number;
	items: { item: string; price: number; quantity: number; amount: number }[];
	discount: number;
	discount_kind: "Code" | "Early Bird" | "Group" | "Freely Given" | "Sibling" | "Multi-Session" | null;
	discount_until: string | null;
	/** Who pays instead of the family. */
	sponsor: string | null;
	due: number;
	due_today: number;
	is_free: boolean;
}

export interface Quote {
	lines: QuoteLine[];
	discount_code_error: string | null;
	/** Of all lines, whatever status they get. */
	due: number;
	/** The deposits, without the lines that wait for a place or for the camp. */
	due_today: number;
	credit: number;
	can_pay_deposit: boolean;
	mode: "Pay at Camp" | "Online";
}

type Params = { cart: { lines: object[]; join_code: string | null; discount_code: string | null } };

/** What the cart of *register* costs now. */
export function useQuote(register: () => Register) {
	const quote = ref<Quote | null>(null);
	const isReading = ref(false);
	/** Why there is no price, for the family. */
	const problem = ref("");
	const codeError = ref("");
	const { submit } = useChange<Quote, Params>("campit.orders.get_quote");

	async function readQuote(): Promise<void> {
		problem.value = codeError.value = "";
		isReading.value = true;
		// Answers and wishes change no price.
		const lines = getOrderLines(register()).map(({ attendee, session, selection, items }) => ({
			attendee,
			session,
			selection,
			items,
		}));
		const { join_code, discount_code } = cart;
		try {
			quote.value = (await submit({ cart: { lines, join_code, discount_code } }))!;
			codeError.value = quote.value.discount_code_error || "";
			if (codeError.value) cart.discount_code = null;
		} catch (error) {
			quote.value = null;
			problem.value = getErrorText(error);
		}
		isReading.value = false;
	}

	/** What the family pays by card when it registers now. */
	const today = computed(() => {
		if (!quote.value || quote.value.mode !== "Online" || cart.aid) return 0;
		const isDeposit = quote.value.can_pay_deposit && cart.pay === "Deposit";
		return Math.max(round((isDeposit ? quote.value.due_today : getSureDue(quote.value)) - quote.value.credit), 0);
	});

	return { quote, isReading, problem, codeError, today, readQuote };
}

/** Whether the amounts of the line show one by one: not when it is free, or when someone else pays. */
export const hasBill = ({ sponsor, due, is_free, discount }: QuoteLine): boolean =>
	is_free ? !!discount : !(sponsor && !due);

/** What the lines cost that get a place at once. */
export const getSureDue = ({ lines }: Quote): number =>
	round(lines.filter(({ status }) => status === "Confirmed").reduce((sum, { due }) => sum + due, 0));

/** 0.1 + 0.2 is not 0.3 in JavaScript. The server counts by itself. */
const round = (amount: number): number => Math.round(amount * 100) / 100;

/** Why something comes off, in words. */
export function getDiscountReason({ discount_kind, discount_until }: QuoteLine): string {
	switch (discount_kind) {
		case "Code":
			return __("Code {0}", [cart.discount_code || ""]);
		case "Early Bird":
			return discount_until ? __("Early Bird until {0}", [formatDay(discount_until)]) : __("Early Bird");
		case "Group":
			return __("Comes with a group");
		case "Sibling":
			return __("More than one camper in the family");
		case "Multi-Session":
			return __("More than one camp week");
		case "Freely Given":
			return __("Freely given");
		default:
			return __("Discount");
	}
}
