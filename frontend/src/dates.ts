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

/** "8:05 AM" when it is today, or else "Wed, Dec 23, 8:05 AM", from the camp's own time "2026-12-23 08:05:00". */
export function formatMoment(moment: string): string {
	const [day, time] = moment.split(" ");
	return day === getToday() ? formatTime(time) : __("{0}, {1}", [formatDay(day), formatTime(time)]);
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

/** Now, as a field for a day and a time wants it: "2027-07-05T08:05". */
export function getNow(): string {
	const now = new Date();
	return `${getToday()}T${now.toTimeString().slice(0, 5)}`;
}

/** A moment of the server as such a field wants it, and what somebody typed there for the server. */
export const toField = (moment: string): string => moment.slice(0, 16).replace(" ", "T");
export const fromField = (moment: string): string => moment.replace("T", " ");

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

/** Today here, as "2027-07-05". */
export const getToday = (): string => toText(new Date());

/** The day *count* days after *day*, or before it with a negative count. */
export function addDays(day: string, count: number): string {
	const date = toDate(day);
	date.setDate(date.getDate() + count);
	return toText(date);
}

function toText(date: Date): string {
	const pad = (part: number) => String(part).padStart(2, "0");
	return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}
