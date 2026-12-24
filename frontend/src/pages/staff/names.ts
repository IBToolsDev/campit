// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** Without accents, because someone types with wet hands. */
const simplify = (text: string): string =>
	text
		.normalize("NFD")
		.replace(/\p{Diacritic}/gu, "")
		.toLowerCase();

/** Whether each word of *search* stands somewhere in *name*, as in the search of the gate. */
export function fits(name: string, search: string): boolean {
	const simple = simplify(name);
	return simplify(search)
		.split(/\s+/)
		.every((word) => simple.includes(word));
}
