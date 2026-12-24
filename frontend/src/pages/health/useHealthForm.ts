// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { reactive, ref, watch } from "vue";

import { post, Refusal, useRead } from "@/api";
import { sendFile } from "@/photo";

import type { HealthForm, Medicine, Paper } from "./types";

/** What another parent or the camp changed while this user had the form open: field names, "medications", or the
 * name of a paper. */
export type News = string[];

/** The state of the form after a change, as the camp answers. */
type State = string | { modified: string };

/** The health form of *person*: what the camp has, what is on the screen, and each change, which says what the user
 * has seen. Nothing of it is kept in the browser. */
export function useHealthForm(person: string) {
	const read = useRead<HealthForm>("campit.health_form.get_health_form", {
		person,
	});
	/** What the camp has. */
	const form = ref<HealthForm>();
	/** What is on the screen. */
	const values = reactive<Record<string, string | null>>({});
	const news = ref<News>([]);
	/** In a new season: the medicines about which the family said now that they are still taken. */
	const taken = reactive(new Set<string>());
	/** Whether the user changed anything since the page opened. */
	const hasChanged = ref(false);

	watch(
		() => read.data,
		(fresh) => fresh && !form.value && take(fresh),
		{ immediate: true }
	);

	/** Show what the camp has now, and give what is new to the user. What they typed stays where nobody else changed
	 * the answer. */
	function take(fresh: HealthForm): News {
		const before = form.value;
		form.value = fresh;
		const changed = Object.keys(fresh.values).filter(
			(name) => !before || fresh.values[name] !== before.values[name]
		);
		const unseen = changed.filter((name) => fresh.values[name] !== (values[name] || null));
		for (const name of changed) values[name] = fresh.values[name];
		if (!before) return [];
		const known = before.medications.map((medicine) => JSON.stringify(medicine));
		const isKnown = (medicine: Medicine) => known.includes(JSON.stringify(medicine));
		if (!fresh.medications.every(isKnown) || known.length !== fresh.medications.length)
			unseen.push("medications");
		// An answer was about the medicine as it stood there.
		for (const name of taken)
			if (!fresh.medications.some((one) => one.medication === name && isKnown(one))) taken.delete(name);
		const papers = Object.keys(fresh.documents) as Paper[];
		return [...unseen, ...papers.filter((name) => fresh.documents[name] !== before.documents[name])];
	}

	/** Read the form again. Without a connection the screen stays as it is. */
	async function look(): Promise<News> {
		await read.reload();
		return read.data && !read.error ? take(read.data) : [];
	}

	/** Make one *change*, and give the state after it. When someone else was faster, the camp refuses the change:
	 * then the screen shows what is new. */
	async function write<T extends State = string>(
		change: (seen: Record<string, string>) => Promise<T>,
	): Promise<T> {
		const seen = form.value!.modified;
		news.value = [];
		try {
			const state = await change(seen ? { modified: seen } : {});
			form.value!.modified = typeof state === "string" ? state : state.modified;
			hasChanged.value = true;
			return state;
		} catch (error) {
			if (!(error instanceof Refusal)) throw error;
			const unseen = await look();
			if (form.value!.modified === seen) throw error;
			// Such as a review by the nurse, which changes nothing that a family sees.
			if (!unseen.length) return write(change);
			news.value = unseen;
			throw error;
		}
	}

	const send = <T extends State = string>(
		method: string,
		change: Record<string, unknown>,
	) => write<T>((seen) => post<T>(`campit.health_form.${method}`, { person, ...change, ...seen }));

	return {
		read,
		form,
		values,
		news,
		taken,
		hasChanged,

		/** Keep the answers of one step. */
		async save(answers: Record<string, string | null>) {
			const stored = form.value!.values;
			if (Object.keys(answers).every((name) => (answers[name] || null) === stored[name])) return;
			await send("save_health_form", { values: answers });
			Object.assign(stored, answers);
		},
		async copyFrom(source: string) {
			await send("copy_from", { source });
			await look();
		},
		async saveMedicine(medication: string | null, medicine: Record<string, unknown>) {
			const change = { medication, values: medicine };
			const saved = await send<{ medication: string; modified: string }>("save_medication", change);
			await look();
			// Whoever has just written it down has answered.
			taken.add(saved.medication);
		},
		async removeMedicine(medication: string) {
			await send("remove_medication", { medication });
			await look();
		},
		async addPaper(field: Paper, file: File) {
			const record = { person, field };
			await write((seen) =>
				sendFile<string>("campit.health_form.upload_document", file, {
					...record,
					...seen,
				})
			);
			await look();
		},
		async removePaper(field: Paper) {
			await send("remove_document", { field });
			await look();
		},
		finish: (send_key: string, consents: Record<string, unknown>[]) =>
			send("confirm_health_form", { send_key, consents, still_taken: [...taken] }),
	};
}
