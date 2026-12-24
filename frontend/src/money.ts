// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { boot } from "./boot";
import { __ } from "./translate";

/** Whether families pay for camp. A free camp shows nothing about money. */
export const isPaid = boot.payment_mode !== "Free";

const format = new Intl.NumberFormat(
	document.documentElement.lang,
	boot.currency ? { style: "currency", currency: boot.currency } : { minimumFractionDigits: 2 },
);

/** "$300.00", as campit.cmp_money.amounts.format_money() writes it on the public pages. */
export const formatMoney = (amount: number): string => format.format(amount);

/** What an account pays next, and until when, as campit.cmp_money.account.describe_due() gives it. */
export interface Due {
	pay_now: number;
	due_on: string | null;
	is_due_now: boolean;
	/** The rest is due later. */
	is_deposit: boolean;
}

/** For the day itself, when "by" and a date would sound as if there were time. */
export const getDueNow = (due: Due): string =>
	due.is_deposit
		? __("The deposit of {0} is due now.", [formatMoney(due.pay_now)])
		: __("{0} is due now.", [formatMoney(due.pay_now)]);

/** "$300.00", "From $250.00" when it depends on the choice, or "Free". */
export function formatPrices(prices: number[]): string {
	const lowest = Math.min(...prices);
	const highest = Math.max(...prices);
	if (!prices.length || !highest) return __("Free");
	return lowest === highest ? formatMoney(lowest) : __("From {0}", [formatMoney(lowest)]);
}
