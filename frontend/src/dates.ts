// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "./translate";

const language = document.documentElement.lang;
const SHORT: Intl.DateTimeFormatOptions = { month: "short", day: "numeric" };

/** "2027-07-05" as that day here. JavaScript reads it as midnight in London, which is the day before in America. */
function toDate(day: string): Date {
	const [year, month, date] = day.split("-").map(Number);
	return new Date(year, month - 1, date);
}

/** "Mon, Jul 5", with the year when it is another one than now. */
export function formatDay(day: string): string {
	const isThisYear = toDate(day).getFullYear() === new Date().getFullYear();
	return format(day, { weekday: "short", year: isThisYear ? undefined : "numeric" });
}

/** The first and the last day of a camp week, or its one day: "Mon, Jul 5 to Sat, Jul 10, 2027". */
export function formatDays(first: string, last: string): string {
	if (first === last) return formatDay(first);
	const isSameYear = first.slice(0, 4) === last.slice(0, 4);
	return __("{0} to {1}", [isSameYear ? format(first, { weekday: "short" }) : formatDay(first), formatDay(last)]);
}

/** The same where there is little room, without the weekdays: "Jul 5 to Jul 10". */
export function formatShortDays(first: string, last: string): string {
	// A day stays whole, so that a narrow row breaks between the two.
	const [from, to] = [first, last].map((day) => format(day).replaceAll(" ", "\u00a0"));
	return first === last ? from : __("{0} to {1}", [from, to]);
}

function format(day: string, more: Intl.DateTimeFormatOptions = {}): string {
	return toDate(day).toLocaleDateString(language, { ...SHORT, ...more });
}

/** "3:00 PM" from "15:00:00". */
export function formatTime(time: string): string {
	const [hour, minute] = time.split(":").map(Number);
	return new Date(2000, 0, 1, hour, minute).toLocaleTimeString(language, {
		hour: "numeric",
		minute: "2-digit",
	});
}

/** The end of a time to pay, such as "3:45 PM" today and "Sat, Jul 10, 3:45 PM" on another day. The camp's own
 * time, as "2027-07-10 15:45:00". */
export function formatMoment(moment: string): string {
	const [day, time] = moment.split(" ");
	return day === getToday() ? formatTime(time) : __("{0}, {1}", [formatDay(day), formatTime(time)]);
}

/** Today here, as "2027-07-05". */
export function getToday(): string {
	const now = new Date();
	const pad = (part: number) => String(part).padStart(2, "0");
	return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
