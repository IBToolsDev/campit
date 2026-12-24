// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { post } from "./api";

/** In pixels, as in campit/photos.py. */
const LONGEST_SIDE = 800;
/** The same for a photo of a paper, as in campit/uploads.py, so that the small print stays readable. */
const LONGEST_SIDE_OF_PAPER = 1600;

/** *file* as a small JPEG, which a phone sends fast on a slow connection. Fails when it is no picture. */
export async function shrink(file: File, longestSide = LONGEST_SIDE): Promise<Blob> {
	const image = new Image();
	image.src = URL.createObjectURL(file);
	try {
		await image.decode();
	} finally {
		URL.revokeObjectURL(image.src);
	}
	const scale = Math.min(1, longestSide / Math.max(image.naturalWidth, image.naturalHeight));
	const canvas = document.createElement("canvas");
	canvas.width = Math.round(image.naturalWidth * scale);
	canvas.height = Math.round(image.naturalHeight * scale);
	canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
	return new Promise((resolve, reject) =>
		canvas.toBlob((small) => (small ? resolve(small) : reject(new Error())), "image/jpeg", 0.85)
	);
}

/** Send *photo* to *method*, which gives it to *record*, such as {person: "CPER-0001"}, instead of the one before. */
export async function savePhoto(method: string, record: Record<string, string>, photo: Blob): Promise<void> {
	const body = new FormData();
	for (const [name, value] of Object.entries(record)) body.append(name, value);
	body.append("file", photo, "photo.jpg");
	const answer = await fetch(`/api/method/${method}`, {
		method: "POST",
		headers: {
			"X-Frappe-CSRF-Token": window.csrf_token || "",
			Accept: "application/json",
		},
		body,
	});
	if (!answer.ok) throw new Error();
}

/** Send the photo or the PDF *file* of a paper to *method*, with *record*, such as {person: "CPER-0001"}. A photo
 * gets small first, and what is no photo goes as it is, for the camp to say what it takes. */
export async function sendFile<T>(
	method: string,
	file: File,
	record: Record<string, string> = {}
): Promise<T> {
	const small = file.type.startsWith("image/")
		? await shrink(file, LONGEST_SIDE_OF_PAPER).catch(() => file)
		: file;
	const body = new FormData();
	for (const [name, value] of Object.entries(record)) body.append(name, value);
	body.append("file", small, file.name);
	return post<T>(method, body);
}
