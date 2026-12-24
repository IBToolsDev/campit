# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A form or a waiver in the web app: what a family reads, and what they send back.

Only this makes a signature. A guardian signs for the children, and an adult for themselves. The text is kept with
the signature, beside the typed name, who was signed in, the time and the address of the phone. A correction is a
new response.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, now_datetime, nowdate

from campit.accounts import get_tidy_name
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import WAIVER
from campit.cmp_camp.household import (
	get_guardians_for,
	get_own_person,
	get_person,
	signs_for,
	speaks_for_themselves,
)
from campit.cmp_camp.questions import get_questions, is_own_private_file
from campit.cmp_camp.required_forms import (
	NEEDS_CORRECTION,
	add_response,
	get_form_state,
	get_listed,
	get_needed_forms,
)
from campit.home import get_own_registrations
from campit.orders import MOST_LINES, ORDER_KEY, retry_when_busy
from campit.photos import get_photo_address
from campit.sealed import sealed_request


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_form(form: str, registration: str) -> dict:
	"""*form* as someone needs it for *registration*, and everyone else for whom the user can send it.

	`note` and `answers` are there when the office asked for a correction.
	"""
	[asked] = check_registrations(form, [registration])
	doc = frappe.get_cached_doc("Cmp Question Set", form)
	state = get_form_state(doc, asked)
	is_waiver = doc.kind == WAIVER
	return {
		**get_questions(form),
		"body": doc.body if is_waiver else None,
		"version": doc.version if is_waiver else None,
		"requires_signature": bool(doc.requires_signature),
		"note": state.note,
		"answers": get_last_answers(doc, state.response, asked) if state.state == NEEDS_CORRECTION else {},
		"people": get_people(doc),
	}


def get_people(form: Document) -> list[dict]:
	"""Everyone for whom the signed-in user can send *form*, the next camp week first."""
	rows = [
		row
		for row in get_own_registrations({"event.end_date": (">=", nowdate())})
		if signs_for(row.attendee) and is_needed(form.name, row)
	]
	listed = get_listed(form, rows)
	people = {"name": ("in", [row.attendee for row, _state in listed])}
	first_names = dict(frappe.get_all("Cmp Person", people, ["name", "first_name"], as_list=True))
	return [
		{
			"registration": row.name,
			"person": row.attendee,
			"first_name": first_names[row.attendee],
			"photo": get_photo_address(row.attendee, row.photo),
			"session_title": row.session_title,
			"state": state.state,
		}
		for row, state in listed
	]


def get_last_answers(form: Document, response: str, registration: frappe._dict) -> dict[str, str]:
	"""What was answered last, to start a correction of *registration* from. Nothing for someone who may not read it,
	and a file only for the one who added it.
	"""
	doc = frappe.get_doc("Cmp Form Response", response)
	if not can_read_answers(form, doc, registration):
		return {}
	files = {question.fieldname for question in form.questions if question.question_type == "Attach"}
	return {
		row.question: row.answer
		for row in doc.answers
		if row.question not in files or is_own_private_file(row.answer)
	}


def can_read_answers(form: Document, response: Document, registration: frappe._dict) -> bool:
	"""True for the one who gave the answers, and for the other guardians of a child in the same household.

	The answers to a confidential form are for the one who gave them. So are those about someone of adult age, who
	reads none that a parent gave before the birthday.
	"""
	own = get_person(frappe.session.user)
	if response.person == own:
		return True
	if form.is_confidential or speaks_for_themselves(registration.attendee):
		return False
	return {own, response.person} <= set(get_guardians_for(registration.attendee, registration.household))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def submit_form(
	form: str,
	registrations: list[str],
	answers: dict,
	send_key: str,
	version: int | None = None,
	signer_name: str | None = None,
	agreed: bool = False,
) -> list[str]:
	"""Send *form* for each of *registrations*, all or none. Returns the name of one response for each.

	The browser makes *send_key* once, so that a second try finds the first one. *version* is that of the text that
	the family read.
	"""
	return send_form(form, registrations, answers, send_key, version, signer_name, agreed)


def send_form(
	form: str,
	registrations: list[str],
	answers: dict,
	send_key: str,
	version: int | None,
	signer_name: str | None,
	agreed: bool,
) -> list[str]:
	"""`submit_form` for a method that sends more in the same request, and has `retry_when_busy` itself."""
	if not ORDER_KEY.fullmatch(send_key) or not 0 < len(registrations) <= MOST_LINES:
		refuse_unreadable()
	# Before any other read, which could answer from before the wait. It makes two taps of one user wait in line.
	person = get_own_person(for_update=True)
	sent = get_sent(form, send_key, person)
	if waiting := [name for name in dict.fromkeys(registrations) if name not in sent]:
		rows = check_registrations(form, waiting)
		doc = frappe.get_cached_doc("Cmp Question Set", form)
		if doc.questions and len(registrations) > 1:
			frappe.throw(_("Please answer these questions for one person at a time."))
		values = {
			"person": person,
			"send_key": send_key,
			"answers": [{"question": question, "answer": answer} for question, answer in answers.items()],
			# A signature alone gives the office nothing to do.
			"status": "New" if doc.questions else "Processed",
			**get_signature(doc, version, signer_name, agreed),
		}
		sent.update({row.name: add_response(doc, row, **values) for row in rows})
	return [sent[name] for name in registrations]


def get_sent(form: str, send_key: str, person: str) -> dict[str, str]:
	"""{registration: response} of what an earlier try with *send_key* stored.

	A locking read, because the first try can have ended while this one waited.
	"""
	fields = ["name", "question_set", "registration", "person"]
	rows = frappe.db.get_values(
		"Cmp Form Response", {"send_key": send_key}, fields, for_update=True, as_dict=True
	)
	if any(row.person != person for row in rows):
		refuse_unreadable()
	return {row.registration: row.name for row in rows if row.question_set == form}


def check_registrations(form: str, names: list[str]) -> list[frappe._dict]:
	"""The registrations *names* of the signed-in user's family, or a refusal when one of them does not need *form*.

	One of another family gets the words for one that does not exist.
	"""
	rows = {row.name: row for row in get_own_registrations({"name": ("in", names)})}
	if rows.keys() != set(names):
		frappe.throw(_("This registration is not in your family."), frappe.PermissionError)
	for row in rows.values():
		if not signs_for(row.attendee):
			frappe.throw(_("Please ask a parent or guardian to fill in this form."), frappe.PermissionError)
		if not is_needed(form, row):
			frappe.throw(_("The camp does not ask for this form any more. Please look at your forms again."))
	return [rows[name] for name in names]


def is_needed(form: str, row: frappe._dict) -> bool:
	return any(needed.name == form for needed in get_needed_forms(row))


def get_signature(form: Document, version: int | None, signer_name: str | None, agreed: bool) -> dict:
	"""What a response keeps as proof of what was read and signed, or a refusal. Nothing for a plain form."""
	if form.kind != WAIVER:
		return {}
	if version != form.version:
		frappe.throw(_("The text has changed. Please read it again."))
	text = {"agreement_version": form.version, "agreement_text": form.body}
	if not form.requires_signature:
		return text

	if not cstr(signer_name).strip():
		frappe.throw(_("Please type your full name."))
	if not agreed:
		frappe.throw(_("Please tick I agree."))
	return {
		**text,
		"signer_name": get_tidy_name(signer_name),
		"agreed": 1,
		"signed_on": now_datetime(),
		"signed_ip": frappe.local.request_ip,
	}


def refuse_unreadable() -> None:
	"""The web app never sends this, so the sentence only has to tell the family what to do."""
	frappe.throw(_("This form cannot be read. Please load the page again."))
