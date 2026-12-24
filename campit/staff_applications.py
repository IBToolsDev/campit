# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Applying to serve at camp in the web app, and the Staff screen: the application, the camp weeks in which someone
serves, and what they still need before.

The questions are the camp's own form of the kind Application, and only `send_application` makes a response that
counts as one. What a stage does is in campit/cmp_camp/hiring.py, and the referees are in campit/references.py.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, nowdate

from campit.accounts import get_address, get_tidy_email, get_tidy_name
from campit.cmp_camp.derived import ADULT, get_age, get_life_stage, get_season
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import (
	APPLICATION,
	REFERENCE,
	get_active_form,
	get_missing_kinds,
)
from campit.cmp_camp.hiring import (
	APPLIED,
	HIRED,
	INTERVIEW,
	NOT_HIRED,
	OFFERED,
	OPEN_STAGES,
	REQUESTED,
	RESPONSE,
	WITHDRAWN,
	get_referees,
)
from campit.cmp_camp.household import get_own_person, get_person
from campit.cmp_camp.questions import get_questions
from campit.cmp_camp.readiness import get_all_items
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_camp.staff import get_staff_registrations
from campit.form_page import refuse_unreadable
from campit.forms_page import list_items
from campit.home import get_own_registrations
from campit.office_notices import tell_of_new_application
from campit.orders import ORDER_KEY, retry_when_busy
from campit.public_pages import get_contact
from campit.references import check_addresses, request_reference
from campit.sealed import sealed_request

# The Withdrawn ones count too, or someone could make the camp write to strangers without end.
APPLICATIONS_IN_A_SEASON = 3


def get_forms() -> tuple[Document, Document | None] | None:
	"""The form of an application and the one for its referees, or None while the camp takes no applications."""
	if not frappe.get_cached_doc("Cmp Settings").enable_staff_hiring or get_missing_kinds():
		return None
	return get_active_form(APPLICATION), get_active_form(REFERENCE)


def get_closed_text() -> str:
	return _("The camp takes no applications right now.")


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_application_form() -> dict:
	"""The questions of an application, and whether the signed-in user can send one.

	{form, references_needed, person, needs_birth_date, can_apply, why_not, contact}. Someone without a birth date
	adds it first (`family.save_person`), and then this answers again.
	"""
	person = get_own_person()
	forms = get_forms()
	why_not = get_refusal(person, forms)
	return {
		"form": get_questions(forms[0].name) if forms else None,
		"references_needed": forms[0].references_needed if forms else 0,
		"person": person,
		"needs_birth_date": not frappe.db.get_value("Cmp Person", person, "birth_date"),
		"can_apply": not why_not,
		"why_not": why_not,
		"contact": get_contact(),
	}


def get_refusal(person: str, forms: tuple | None, for_update: bool = False) -> str | None:
	"""Why *person* cannot apply now, in words, or None. A missing birth date is no refusal in here."""
	if not forms:
		return get_closed_text()
	birth_date = frappe.db.get_value("Cmp Person", person, "birth_date", for_update=for_update)
	if birth_date and get_life_stage(None, get_age(birth_date)) != ADULT:
		return _("Please call the camp.")
	sent = get_applications(person, for_update)
	if any(row.stage != WITHDRAWN for row in sent):
		return _("We have your application for this season already. You find it under Staff.")
	if len(sent) >= APPLICATIONS_IN_A_SEASON:
		return _("You have applied several times this season. Please call the camp.")
	return None


def get_applications(person: str, for_update: bool = False) -> list[frappe._dict]:
	"""The applications of *person* in this season, the newest first, with name, stage, creation and send_key."""
	start, _end = get_season(nowdate())
	return frappe.db.get_values(
		RESPONSE,
		{"person": person, "kind": APPLICATION, "creation": (">=", start)},
		["name", "stage", "creation", "send_key"],
		order_by="creation desc, name desc",
		for_update=for_update,
		as_dict=True,
	)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def send_application(answers: dict, referees: list[dict], send_key: str) -> str:
	"""Apply to serve at camp, and let the camp write to each of *referees*, {name, email, relationship}.

	Returns the name of the application. The browser makes *send_key* once, so that a second try finds the first one.
	"""
	if not ORDER_KEY.fullmatch(send_key):
		refuse_unreadable()
	# Before any other read, which could answer from before the wait. It makes two taps wait in line.
	person = get_own_person(for_update=True)
	if sent := frappe.db.get_value(
		RESPONSE, {"send_key": send_key, "person": person, "kind": APPLICATION}, "name", for_update=True
	):
		return sent
	forms = get_forms()
	if refusal := get_refusal(person, forms, for_update=True):
		frappe.throw(refusal)

	form, reference_form = forms
	applicant = get_applicant(person)
	referees = read_referees(referees, form.references_needed, person)
	application = frappe.get_doc(
		{
			"doctype": RESPONSE,
			"question_set": form.name,
			"stage": APPLIED,
			"person": person,
			**applicant,
			"send_key": send_key,
			"answers": [{"question": question, "answer": answer} for question, answer in answers.items()],
		}
	)
	application.save_by_code()
	for referee in referees:
		request_reference(application, reference_form.name, referee)
	tell_of_new_application()
	return application.name


def get_applicant(person: str) -> dict[str, str]:
	"""The name and the address of *person* for their application. A referee reads the name in an email."""
	values = frappe.db.get_value(
		"Cmp Person", person, ["first_name", "last_name", "full_name", "birth_date"], as_dict=True
	)
	if not values.pop("birth_date"):
		frappe.throw(_("Please add your birth date."))
	try:
		get_tidy_name(values.pop("full_name"))
	except frappe.InvalidNameError:
		frappe.clear_last_message()
		frappe.throw(_("Your own name has a digit or a sign in it. Please correct it under Family."))
	return {**values, "email": get_address(frappe.session.user)}


def read_referees(referees: list[dict], needed: int, person: str) -> list[dict]:
	"""*referees* as `request_reference` takes them, or a refusal that says which one is wrong."""
	if len(referees) != needed:
		frappe.throw(_("The camp asks for {0} referees.").format(needed))
	found = []
	for number, referee in enumerate(referees, 1):
		values = {field: cstr(referee.get(field)) for field in ("name", "email", "relationship")}
		try:
			name, email = get_tidy_name(values["name"]), get_tidy_email(values["email"])
		except (frappe.InvalidNameError, frappe.InvalidEmailAddressError) as error:
			frappe.clear_last_message()
			frappe.throw(_("Referee {0}: {1}").format(number, str(error)), type(error))
		relationship = " ".join(values["relationship"].split())
		if not relationship:
			frappe.throw(_("Referee {0}: write how you know each other.").format(number))
		if len(relationship) > 140:
			frappe.throw(_("Referee {0}: write less about how you know each other.").format(number))
		first_name, _space, last_name = name.rpartition(" ")
		found.append(
			{
				"first_name": first_name or last_name,
				"last_name": last_name if first_name else None,
				"email": email,
				"relationship": relationship,
			}
		)
	check_addresses(person, [referee["email"] for referee in found])
	return found


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def withdraw_application(application: str) -> None:
	"""Take back an application of the signed-in user on which the camp has not decided. The links of its referees end."""
	mine = {"name": application, "person": get_own_person(), "kind": APPLICATION}
	if not frappe.db.get_value(RESPONSE, mine, "name", for_update=True):
		frappe.throw(_("This application is not yours."), frappe.PermissionError)
	doc = frappe.get_doc(RESPONSE, application, for_update=True)
	if doc.stage == WITHDRAWN:
		# A second tap.
		return
	if doc.stage not in OPEN_STAGES:
		frappe.throw(_("The camp has decided about this application. Please call the camp."))
	doc.save_by_code(stage=WITHDRAWN)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_staff_page() -> dict:
	"""The Staff screen of the signed-in user: how far the application is, the camp weeks, and what is still to do.

	{application: {name, stage, text, sent_on, can_withdraw, referees: [{name, is_answered}]} or None, can_apply,
	contact, weeks: [{registration, session_title, start_date, end_date, position}], items, is_ready}. The items are
	those of the Forms screen that are not done, with the staff checks. What nobody can do yet, such as the health form
	of a later season, is not among them, but then it is not ready.
	"""
	person = get_own_person()
	places = {"is_staff": 1, "status": CONFIRMED, "event.end_date": (">=", nowdate())}
	# A parent sees the places of a child here too, but these stand on their Home.
	rows = [row for row in get_own_registrations(places) if row.attendee == person]
	return {
		"application": get_application(person),
		"can_apply": not get_refusal(person, get_forms()),
		"contact": get_contact(),
		"weeks": [
			{
				"registration": row.name,
				"position": row.selection,
				**{field: row[field] for field in ("session_title", "start_date", "end_date")},
			}
			for row in rows
		],
		"items": [item for item in list_items(rows) if item["state"] != DONE],
		"is_ready": all(item["state"] == DONE for items in get_all_items(rows).values() for item in items),
	}


def get_application(person: str) -> dict | None:
	"""What *person* reads about their application of this season. Of the referees only the name that they typed, and
	whether there is an answer.
	"""
	sent = get_current_application(person)
	if not sent:
		return None
	return {
		"name": sent.name,
		"stage": sent.stage,
		"text": get_stage_text(sent.stage),
		"sent_on": str(sent.creation.date()),
		"can_withdraw": sent.stage in OPEN_STAGES,
		"referees": [
			{"name": row.full_name, "is_answered": row.status != REQUESTED} for row in get_referees(sent.name)
		],
	}


def get_current_application(person: str) -> frappe._dict | None:
	"""The newest application of *person* in this season, unless they took it back."""
	sent = get_applications(person)
	return sent[0] if sent and sent[0].stage != WITHDRAWN else None


def get_stage_text(stage: str) -> str:
	return {
		APPLIED: _("We have your application"),
		INTERVIEW: _("We would like to talk with you"),
		OFFERED: _("We offer you a place. Please call the camp to accept it."),
		HIRED: _("You are on the staff"),
		NOT_HIRED: _("This application is closed. If you have a question, please call the camp."),
	}[stage]


def has_staff_page(user: str) -> bool:
	"""True when the web app shows *user* the tab Staff: they applied in this season, or serve in a camp week that is
	not over.
	"""
	person = get_person(user)
	return bool(person) and bool(
		get_current_application(person)
		or get_staff_registrations({"attendee": person, "event.end_date": (">=", nowdate())})
	)
