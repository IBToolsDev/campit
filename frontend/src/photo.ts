// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** In pixels, as in campit/photos.py. */
const LONGEST_SIDE = 800;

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
