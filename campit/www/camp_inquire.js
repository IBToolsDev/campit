// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/* global sendForm */
// The form of /camp/inquire (campit/inquiries.py), sent by templates/camp/form.js.
if (document.querySelector("form")) {
	sendForm("campit.inquiries.send_inquiry", {
		getValues: () => ({
			session: document.getElementById("session")?.value || null,
			full_name: document.getElementById("full_name").value,
			email: document.getElementById("email").value,
		}),
		fields: { InvalidNameError: "full_name", InvalidEmailAddressError: "email" },
	});
}
