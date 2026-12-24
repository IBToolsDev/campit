# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The nurse's review of a health form: what staff may know, and a question to the family.

Reviewed keeps what the warnings were (`reviewed_facts`), so that a later change by the family stands out. A
question stays in Campit: the email says only that the nurse has one.
"""

import frappe
from frappe import _

from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.placeholders import get_person_values, render
from campit.cmp_camp.recipients import (
	Recipient,
	Subject,
	get_details,
	get_key,
	get_readers,
	leave_out_shared,
)
from campit.cmp_camp.sending import send_email
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import FOLLOW_UP, REVIEWED
from campit.orders import retry_when_busy
from campit.sealed import sealed_request


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def review(
	profile: str,
	status: str,
	staff_note: str | None,
	staff_activity_limits: str | None,
	modified: str,
	question: str | None = None,
) -> None:
	"""Keep what the nurse decided about the health form *profile*, which she read as of *modified*.

	*status* is Reviewed, or Needs Follow-Up with the *question*, which sends messages.
	"""
	doc = frappe.get_doc("Cmp Health Profile", profile, for_update=True)
	doc.check_permission("write")
	asks = status == FOLLOW_UP
	question = (question or "").strip() or None
	if status not in (REVIEWED, FOLLOW_UP):
		frappe.throw(_("Choose Reviewed or Needs Follow-Up."))
	if asks and not question:
		frappe.throw(_("Type what you want to ask the family."))

	values = {
		"review_status": status,
		"review_question": question if asks else None,
		"staff_note": (staff_note or "").strip() or None,
		"staff_activity_limits": (staff_activity_limits or "").strip() or None,
	}
	is_new_question = asks and (doc.review_status, doc.review_question) != (status, question)
	is_stored = all(doc.get(field) == value for field, value in values.items())
	doc.check_is_seen(modified, is_stored)
	if is_stored:
		return

	doc.set_review(values, frappe.session.user)
	doc.save()
	if is_new_question:
		frappe.enqueue("campit.cmp_health.review.send_question", profile=doc.name, enqueue_after_commit=True)


def send_question(profile: str) -> None:
	"""Ask the guardians in each household of the child, or an adult themselves, to call the camp. The copy is on the
	health form, because Camp Finance opens the page of a person too.
	"""
	doc = frappe.get_doc("Cmp Health Profile", profile)
	if doc.review_status != FOLLOW_UP:
		return
	subject, message = email_templates.get_template(email_templates.HEALTH_QUESTION)
	camper = frappe.db.get_value("Cmp Person", doc.person, "first_name")
	recipients = get_recipients(doc.subjects)
	names = get_person_values([recipient.person for recipient in recipients])
	for recipient in recipients:
		values = {**names[recipient.person], "camper": camper}
		send_email(
			recipient,
			render(subject, values),
			render(message, values, is_html=True),
			[(doc.doctype, doc.name)],
			template=email_templates.HEALTH_QUESTION,
			is_private=True,
		)


def get_recipients(subjects: list[Subject]) -> list[Recipient]:
	"""Who gets an email about *subjects*, one for each address."""
	readers = get_readers(subjects)
	details = get_details(reader for found in readers.values() for reader in found)
	reached = leave_out_shared(readers, details, "primary_email")
	recipients = {}
	for reader in (reader for found in reached.values() for reader in found):
		address = details[reader].primary_email
		if address and not is_globally_unsubscribed(address):
			recipients.setdefault(get_key(address), Recipient(reader, address))
	return list(recipients.values())
