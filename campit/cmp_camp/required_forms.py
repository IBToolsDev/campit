# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The forms and waivers that someone needs for a camp week, and whether they are done.

A confirmed registration needs each active form for campers, or for staff, that fits its camp week. The newest
response about the person decides whether the form is done, so an older one never counts again.

A response counts when a family sent it (campit/form_page.py) or when the office received it on paper. It lasts for
the season of the camp week that it was made for, never of the day it was signed on: a waiver signed in August for
a camp week in June counts in June.

*registration* is a Cmp Registration or a row of `home.get_own_registrations`. Reading many at once, get *forms*
and *responses* once and hand them in.
"""

from collections.abc import Hashable, Iterable
from datetime import date

import frappe
from frappe import N_, _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.model.document import Document
from frappe.utils import escape_html, getdate

from campit.cmp_camp.copy_season import get_origins
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import (
	ANNUAL,
	EVERY_CAMPER,
	EVERY_STAFF_MEMBER,
	NEEDED_KINDS,
	NOT_REQUIRED,
	PER_SESSION,
)
from campit.cmp_camp.household import get_forgotten_users
from campit.cmp_camp.questions import is_own_private_file
from campit.cmp_camp.seats import CONFIRMED, is_staff_selection
from campit.sealed import sealed_request

# The states of a form. The third is also the status of a response that the office sends back.
MISSING, EXPIRED, NEEDS_CORRECTION, DONE = N_("Missing"), N_("Expired"), N_("Needs Correction"), N_("Done")
FORM_FIELDS = (
	"name",
	"title",
	"kind",
	"needed_for",
	"session_type",
	"event",
	"valid_for",
	"due_days_before",
	"blocks_check_in",
	"with_health_form",
	"is_confidential",
)


def get_required_forms() -> list[frappe._dict]:
	"""The forms in use that campers or staff need, in the order of their titles."""
	filters = {"is_active": 1, "kind": ("in", NEEDED_KINDS), "needed_for": ("!=", NOT_REQUIRED)}
	return frappe.get_all("Cmp Question Set", filters=filters, fields=FORM_FIELDS, order_by="title, name")


def get_session(registration: frappe._dict | Document) -> Document:
	return frappe.get_cached_doc("Cmp Session", registration.get("event") or registration.get("session"))


def is_asked(registration: frappe._dict | Document) -> bool:
	"""The camp asks for something once a registration is confirmed, and until the camp week is over."""
	return registration.status == CONFIRMED and not is_over(registration)


def is_over(registration: frappe._dict | Document) -> bool:
	return getdate(get_session(registration).end_date) < getdate()


def get_needed_forms(
	registration: frappe._dict | Document, forms: list[frappe._dict] | None = None
) -> list[frappe._dict]:
	"""The forms that *registration* needs: none before it is confirmed and none after the camp week.

	A form for one camp week is for its copies in later seasons too.
	"""
	if not is_asked(registration):
		return []
	session = get_session(registration)
	is_staff = is_staff_selection(session, registration.selection)
	return [
		form
		for form in (get_required_forms() if forms is None else forms)
		if form.needed_for == (EVERY_STAFF_MEMBER if is_staff else EVERY_CAMPER)
		and (form.session_type or session.session_type) == session.session_type
		and (not form.event or form.event in get_origins(session.name))
	]


def get_responses(people: Iterable[str]) -> dict[tuple[str, str], list[frappe._dict]]:
	"""{(form, person): the responses about this person, the newest first}.

	Only a response that counts names its subject (Cmp Form Response).
	"""
	rows = frappe.get_all(
		"Cmp Form Response",
		filters={"subject": ("in", list(people))},
		fields=["name", "question_set", "subject", "event", "status", "correction_note", "valid_until"],
		order_by="creation desc, name desc",
	)
	responses = {}
	for row in rows:
		responses.setdefault((row.question_set, row.subject), []).append(row)
	return responses


def get_newest(
	form: frappe._dict | Document, person: str, session: str, responses: dict | None = None
) -> frappe._dict | None:
	"""The response to *form* that decides about *person* in the camp week *session*."""
	responses = get_responses([person]) if responses is None else responses
	for response in responses.get((form.name, person), []):
		if form.valid_for != PER_SESSION or response.event == session:
			return response
	return None


def get_form_state(
	form: frappe._dict | Document, registration: frappe._dict | Document, responses: dict | None = None
) -> frappe._dict:
	"""How far *form* is for *registration*: its state, the response that decides, the note of the office for a
	correction, and the last day on which the response counts."""
	session = get_session(registration)
	newest = get_newest(form, registration.attendee, session.name, responses)
	if not newest:
		return frappe._dict(state=MISSING, response=None, note=None, valid_until=None)
	# A response from before the form became an Annual one has no day.
	valid_until = newest.valid_until or get_valid_until(form, get_session(newest))
	if newest.status == NEEDS_CORRECTION:
		state = NEEDS_CORRECTION
	elif valid_until and valid_until < getdate(session.start_date):
		state = EXPIRED
	else:
		state = DONE
	return frappe._dict(
		state=state,
		response=newest.name,
		note=newest.correction_note if state == NEEDS_CORRECTION else None,
		valid_until=valid_until,
	)


def get_valid_until(form: frappe._dict | Document, session: Document) -> date | None:
	"""The last day on which a response to *form* that was made for *session* counts, or None when it lasts."""
	return get_season(session.start_date)[1] if form.valid_for == ANNUAL else None


def get_listed(
	form: frappe._dict | Document,
	registrations: list[frappe._dict | Document],
	responses: dict | None = None,
) -> list[tuple[frappe._dict | Document, frappe._dict]]:
	"""Those of *registrations* with which *form* stands in a list of a family, each with its state.

	All of them need the form, and the next camp week comes first.
	"""
	found = [(registration, get_form_state(form, registration, responses)) for registration in registrations]
	return list_once(
		((get_list_key(form, row), row.attendee), state.state, (row, state)) for row, state in found
	)


def get_list_key(form: frappe._dict | Document, registration: frappe._dict | Document) -> str:
	"""The same text for two camp weeks of one person when one response to *form* covers both."""
	return f"{form.name} {registration.name}" if form.valid_for == PER_SESSION else form.name


def list_once[T](entries: Iterable[tuple[Hashable, str, T]]) -> list[T]:
	"""What a family sees of *entries*, (key, state, entry), with one entry for each key.

	The next camp week comes first. What covers several of them stands there with the last one for which it is not
	done: that covers the earlier ones too.
	"""
	listed = {}
	for key, state, entry in entries:
		if key not in listed or state != DONE or listed[key][0] == DONE:
			listed[key] = (state, entry)
	return [entry for _state, entry in listed.values()]


def add_response(form: frappe._dict | Document, registration: frappe._dict | Document, **values) -> str:
	"""Store a response to *form* about the person of *registration*. Returns its name.

	The caller has checked who sends it, and that the registration needs the form.
	"""
	session = get_session(registration)
	response = {
		"doctype": "Cmp Form Response",
		"question_set": form.name,
		"subject": registration.attendee,
		"registration": registration.name,
		"event": session.name,
		"valid_until": get_valid_until(form, session),
		**values,
	}
	response = frappe.get_doc(response)
	response.flags.set_by_code = True
	return response.insert(ignore_permissions=True).name


@frappe.whitelist(methods=["POST"])
@sealed_request
def receive_on_paper(form: str, registration: str, received_on: str, scan: str | None = None) -> str:
	"""Note that the office has *form* on paper. Returns the response, which has no answers and no signature.

	*scan* is the address of a private file that the user uploaded.
	"""
	frappe.only_for("Camp Manager")
	registration = frappe.get_doc("Cmp Registration", registration)
	needed = {needed.name: needed for needed in get_needed_forms(registration)}
	if form not in needed:
		frappe.throw(_("{0} does not need this form.").format(escape_html(registration.attendee_name)))
	if get_form_state(needed[form], registration).state == DONE:
		frappe.throw(_("{0} has done this form already.").format(escape_html(registration.attendee_name)))
	if scan and not is_own_private_file(scan):
		frappe.throw(_("Please add the scan again. Only the camp may see it, so it must be a private file."))
	return add_response(
		needed[form],
		registration,
		status="Processed",
		received_on_paper=1,
		received_on=received_on,
		received_by=frappe.session.user,
		paper_scan=scan,
	)


@frappe.whitelist(methods=["POST"])
@sealed_request
def mark_for_correction(response: str, note: str) -> None:
	"""Ask the family for a new *response*. They read *note* in the camp app."""
	frappe.only_for("Camp Manager")
	doc = frappe.get_doc("Cmp Form Response", response)
	if not doc.subject:
		frappe.throw(_("This form is about nobody in a camp week, so nobody can correct it in the camp app."))
	newest = get_newest(frappe.get_cached_doc("Cmp Question Set", doc.question_set), doc.subject, doc.event)
	if newest.name != doc.name:
		frappe.throw(_("There is a newer one of this form for {0}.").format(escape_html(doc.full_name)))
	doc.update({"status": NEEDS_CORRECTION, "correction_note": note}).save()


@frappe.whitelist(methods=["POST"])
@sealed_request
def delete_response(response: str) -> None:
	"""Delete *response* with its files for good, such as an old waiver that the camp need not show any more, or an
	application with its references.

	No role may delete one, because Frappe would keep a copy in Deleted Document.
	"""
	frappe.only_for("Camp Manager")
	doc = frappe.get_doc("Cmp Form Response", response)
	frappe.delete_doc(doc.doctype, doc.name, ignore_permissions=True, delete_permanently=True)
	filters = {"question_set": doc.question_set, "subject": doc.subject or doc.person}
	make_access_log(doctype=doc.doctype, document=doc.name, method="Delete Form", filters=filters)


def forget_names(request: Document, method: str | None = None) -> None:
	"""on_change of Frappe's request to delete personal data: blank the name on what this person sent without a
	signature. `user_data_fields` cannot tell the two apart."""
	if request.status != "Deleted":
		return
	filters = {"person.user": ("in", get_forgotten_users(request)), "signed_on": ("is", "not set")}
	for name in frappe.get_all("Cmp Form Response", filters=filters, pluck="name"):
		frappe.db.set_value("Cmp Form Response", name, "full_name", None, update_modified=False)
