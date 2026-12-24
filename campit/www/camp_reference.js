// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/* global sendForm */
// The form of /camp/reference/<key> (campit/references.py), sent by templates/camp/form.js.
if (document.querySelector("form")) {
	const { key } = JSON.parse(document.getElementById("page").textContent);
	// The key says who answers, whoever is signed in on this device.
	sendForm("campit.references.answer_reference", {
		getValues: () => ({ key }),
		credentials: "omit",
	});
}
