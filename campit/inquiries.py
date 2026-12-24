# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A church or another group asks for places at /camp/inquire, and the office makes a reservation of it.

A guest only sends: nothing here tells what the camp has. The page asks the questions of the form of the kind
Inquiry, and each inquiry is a Cmp Form Response. The answer names in QUESTIONS are what a reservation reads.
"""

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import cint

from campit.accounts import DAY, get_tidy_email, get_tidy_name
from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.derived import CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import REQUESTED
from campit.cmp_camp.placeholders import get_values, render
from campit.cmp_camp.sending import queue_email
from campit.office_notices import tell_of_new_inquiry
from campit.public_pages import HOUR, can_send_email, limit_calls_for
from campit.public_sessions import get_public_sessions
from campit.sealed import sealed_request

INQUIRY = "Inquiry"
INQUIRIES_FROM_ONE_PLACE = 10
# Of all answers together, in characters.
LONGEST_ANSWERS = 10_000
QUESTIONS = (
	{
		"fieldname": "organization",
		"label": N_("Church or group"),
		"question_type": "Data",
		"is_required": 1,
	},
	{"fieldname": "phone", "label": N_("Phone"), "question_type": "Phone", "is_required": 1},
	{
		"fieldname": "group_size",
		"label": N_("How many campers, about?"),
		"question_type": "Int",
		"is_required": 1,
	},
	{"fieldname": "dates", "label": N_("Other dates that would work for you"), "question_type": "Data"},
	{"fieldname": "notes", "label": N_("What else should we know?"), "question_type": "Small Text"},
)


def get_form() -> Document | None:
	"""The form that the page asks, or None when the camp put its own out of use.

	The first inquiry stores Campit's own form. As a starter record it would make a new camp look like one that is
	in use (setup/sample_data.py).
	"""
	filters = {"kind": INQUIRY}
	order_by = "is_active desc, creation"
	forms = frappe.get_all(
		"Cmp Question Set", filters=filters, fields=["name", "is_active"], order_by=order_by
	)
	if not forms:
		form = {"doctype": "Cmp Question Set", "title": "Group Inquiry", "kind": INQUIRY, "is_active": 1}
		return frappe.get_doc({**form, "questions": QUESTIONS})
	return frappe.get_cached_doc("Cmp Question Set", forms[0].name) if forms[0].is_active else None


# nosemgrep: guest-whitelisted-method (the form that a church fills in before the camp knows it)
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=INQUIRIES_FROM_ONE_PLACE, seconds=HOUR)
@sealed_request
def send_inquiry(full_name: str, email: str, answers: dict, session: str | None = None) -> None:
	"""Keep what a group asks for. *session* is the camp week that it chose, and *answers* are {answer name: answer}."""
	form = get_form()
	if not form:
		frappe.throw(_("The camp takes no requests of groups here. Please call the camp."))
	email, full_name = get_tidy_email(email), get_tidy_name(full_name)
	limit_calls_for(email, "send_inquiry")
	if session and not get_public_sessions(name=session):
		frappe.throw(_("This camp week is no longer on the list. Please choose another one."))
	if len(frappe.as_json(answers)) > LONGEST_ANSWERS:
		frappe.throw(_("Please write less. You can tell us the rest when we call you."))

	response = add_response(form, full_name, email, answers, session)
	tell_of_new_inquiry()
	replied = frappe.cache.make_key(f"campit_inquiry_reply:{email}")
	# nosemgrep: frappe-cache-breaks-multitenancy (make_key puts the site in the key)
	if frappe.cache.set(replied, 1, nx=True, ex=DAY):
		frappe.enqueue(send_reply, enqueue_after_commit=True, response=response.name, email=email)


def add_response(form: Document, full_name: str, email: str, answers: dict, session: str | None) -> Document:
	if not form.name:
		form.insert(ignore_permissions=True)
	first_name, _space, last_name = full_name.rpartition(" ")
	response = {
		"doctype": "Cmp Form Response",
		"question_set": form.name,
		"first_name": first_name or last_name,
		"last_name": last_name if first_name else None,
		"email": email,
		"event": session,
		"answers": [{"question": question, "answer": answer} for question, answer in answers.items()],
	}
	return frappe.get_doc(response).insert(ignore_permissions=True)


def send_reply(response: str, email: str) -> None:
	"""Tell *email* that the inquiry arrived. Anyone can type any address, so it holds nothing that the guest typed."""
	if not can_send_email() or is_globally_unsubscribed(email):
		return
	subject, message = email_templates.get_template(email_templates.INQUIRY)
	values = get_values({})
	about = ("Cmp Form Response", response)
	queue_email(email, render(subject, values), render(message, values, is_html=True), about)


def make_reservation(response: Document, event: str, spots_held: int) -> str:
	"""Turn the inquiry *response* into a Requested reservation of *spots_held* places in the camp week *event*.

	Returns its name. The church and the leader are those that the camp knows already, or new ones. The caller has
	locked *response* and checked the right to change it.
	"""
	answers = {row.question: row.answer for row in response.answers}
	name = (answers.get("organization") or "").strip()
	if not name:
		frappe.throw(_("This form has no name of a church or group. Add the group in Groups yourself."))

	leader = get_leader(response, answers.get("phone"))
	organization = frappe.db.get_value("Cmp Organization", {"organization_name": name}, "name")
	if not organization:
		contact = {"phone": answers.get("phone"), "email": response.email, "primary_contact": leader}
		values = {"doctype": "Cmp Organization", "organization_name": name, **contact}
		organization = frappe.get_doc(values).insert().name
	reservation = {
		"doctype": "Cmp Group Reservation",
		"organization": organization,
		"event": event,
		"leader": leader,
		"spots_held": cint(spots_held),
		"status": REQUESTED,
	}
	reservation = frappe.get_doc(reservation).insert()
	response.update({"group_reservation": reservation.name, "status": "Processed"}).save()
	return reservation.name


def get_leader(response: Document, phone: str | None) -> str:
	"""The adult who has the address of *response*, the one with the same name first, or else a new person."""
	filters = {"primary_email": response.email}
	fields = ["name", "full_name", "life_stage"]
	people = [
		person
		for person in frappe.get_all("Cmp Person", filters=filters, fields=fields, order_by="creation")
		if person.life_stage != CHILD
	]
	if people:
		return max(people, key=lambda person: person.full_name == response.full_name).name
	person = {field: response.get(field) for field in ("first_name", "last_name")}
	person.update(doctype="Cmp Person", primary_email=response.email, primary_phone=phone)
	return frappe.get_doc(person).insert().name


def forget_phone(request: Document, method: str | None = None) -> None:
	"""on_change of Frappe's request to delete personal data: blank the phone number that this person gave. It is an
	answer, and `user_data_fields` reaches no table inside a form.
	"""
	if request.status != "Deleted":
		return
	# Frappe has put the name of the request in place of the address.
	responses = frappe.get_all("Cmp Form Response", filters={"email": request.name}, pluck="name")
	frappe.db.set_value(
		"Cmp Answer",
		{"parenttype": "Cmp Form Response", "parent": ("in", responses), "question": "phone"},
		"answer",
		None,
		update_modified=False,
	)
