# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Email Templates that CampIT sends with, and their first words.

Each is a starter record: a migrate adds one that is missing and changes none, so a camp's own words stay. A camp
that deletes one gets the first words back.
"""

import frappe

from campit.cmp_camp.placeholders import check_placeholders

CONFIRMED = "Camp Registration Confirmed"
WAITLISTED = "Camp Waitlisted"
PROMOTED = "Camp Promoted"
CHANGED = "Camp Registration Changed"

# What the emails about registrations fill in besides the names of the reader.
REGISTRATION_PLACEHOLDERS = ("campers", "camp_weeks", "registrations")

GREETING = "<p>Hello {{ first_name }},</p>"
CLOSING = "<p>If something is wrong or you have a question, answer this email.</p>"
# Template: subject, message, and the placeholders that it may use besides PLACEHOLDERS.
TEMPLATES = {
	CONFIRMED: (
		"Your registration at {{ camp_name }}",
		GREETING
		+ "<p>Thank you for registering with {{ camp_name }}. This is what we have for you.</p>"
		+ "{{ registrations }}"
		+ CLOSING,
		REGISTRATION_PLACEHOLDERS,
	),
	WAITLISTED: (
		"{{ campers }}: on the waitlist at {{ camp_name }}",
		GREETING
		+ "<p>There is no free place in {{ camp_weeks }} right now, so we put {{ campers }} on the waitlist."
		+ " You don't need to do anything.</p>"
		+ "{{ registrations }}"
		+ CLOSING,
		REGISTRATION_PLACEHOLDERS,
	),
	PROMOTED: (
		"A place at {{ camp_name }} for {{ campers }}",
		GREETING
		+ "<p>Good news: there is a place for {{ campers }} in {{ camp_weeks }}.</p>"
		+ "{{ registrations }}"
		+ "<p>If you can't come any more, please tell us soon, so that another camper can.</p>",
		REGISTRATION_PLACEHOLDERS,
	),
	CHANGED: (
		"A change for {{ campers }} at {{ camp_name }}",
		GREETING + "<p>{{ change }}</p>" + "{{ registrations }}" + CLOSING,
		(*REGISTRATION_PLACEHOLDERS, "change"),
	),
}


def insert_starter_templates() -> None:
	"""Add each template that the site does not have."""
	for name, (subject, message, _extra) in TEMPLATES.items():
		if not frappe.db.exists("Email Template", name):
			values = {"doctype": "Email Template", "name": name, "subject": subject, "response": message}
			frappe.get_doc(values).insert(ignore_permissions=True)


def check_template(doc, method: str | None = None) -> None:
	"""Email Template validate: refuse a mistake in one of CampIT's own now, and not when a family registers."""
	if doc.name in TEMPLATES:
		extra = TEMPLATES[doc.name][2]
		check_placeholders(doc.subject, doc.meta.get_translated_label("subject"), extra)
		check_placeholders(doc.response_, doc.meta.get_translated_label("response"), extra)


def get_template(name: str) -> tuple[str, str]:
	"""The subject and the message of one of CampIT's own templates, in the words of the camp."""
	if not frappe.db.exists("Email Template", name):
		insert_starter_templates()
	template = frappe.get_doc("Email Template", name)
	return template.subject, template.response_
