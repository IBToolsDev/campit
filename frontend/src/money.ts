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

/** "$300.00", "From $250.00" when it depends on the choice, or "Free". */
export function formatPrices(prices: number[]): string {
	const lowest = Math.min(...prices);
	const highest = Math.max(...prices);
	if (!prices.length || !highest) return __("Free");
	return lowest === highest ? formatMoney(lowest) : __("From {0}", [formatMoney(lowest)]);
}
