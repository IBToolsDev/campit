# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Placing staff and volunteers in camp weeks: one person, one position and one or more camp weeks, all or none.

Only the office does this. `get_staff_warnings` says what stands in the way, and `add_staff` checks it again. Two
things need a tick of the office: that someone is under the adult age, and that a pickup restriction keeps them from
a child who comes there. Only Camp Managers read about the second one (campit/cmp_camp/pickup.py), and about the staff
checks that someone lacks.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from campit.cmp_camp.derived import get_age
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import APPLICATION
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK, refuse
from campit.cmp_camp.eligibility import get_camper, get_events, get_overlaps, get_staff_refusal
from campit.cmp_camp.household import speaks_for_themselves
from campit.cmp_camp.pickup import find_meetings
from campit.cmp_camp.seats import CONFIRMED, get_taken, lock_orders
from campit.cmp_staff.clearance import DONE, Checks, get_required_types
from campit.cmp_staff.reports import describe
from campit.office import get_guardian
from campit.orders import make_order, retry_when_busy
from campit.sealed import sealed_request

# What the office can confirm.
UNDER_AGE, RESTRICTION = "under_age", "restriction"


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_staff_warnings(person: str, sessions: str | list[str], selection: str) -> dict:
	"""What the office reads before it places *person* as *selection* in the camp weeks *sessions*.

	Returns {refusals, needs, notes, is_under_age, meets_restricted_child, questions}. Each refusal is a sentence, and
	one refuses all. *needs* says which staff checks the position needs. The notes stop nothing. *questions* has what to
	tick, {what `add_staff` gets as confirmed: the sentence}.
	"""
	check_caller(person)
	sessions = [frappe.get_doc("Cmp Session", name) for name in read_list(sessions)]
	taken = get_taken(sessions)
	refusals = [get_staff_refusal(person, session, selection, taken[session.name]) for session in sessions]
	questions = get_questions(person, [session.name for session in sessions])
	return {
		"refusals": [refusal for refusal in refusals if refusal],
		"needs": describe_needs(selection),
		"notes": [
			*get_application_notes(person),
			*get_check_notes(person, sessions, selection),
			*get_overlap_notes(person, sessions),
		],
		"is_under_age": UNDER_AGE in questions,
		"meets_restricted_child": RESTRICTION in questions,
		"questions": questions,
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def add_staff(
	person: str, sessions: str | list[str], selection: str, order_key: str, confirmed: str | list[str]
) -> list[str]:
	"""Place *person* as *selection* in each of *sessions*, and return the names of the registrations. Sends messages.

	*confirmed* holds the questions of `get_staff_warnings` that the office ticked.
	"""
	# Before any other read, as in `orders.place_order`.
	lock_orders()
	# Someone can change their birth date at this moment (`family.save_person`), and the questions ask for it.
	frappe.db.get_value("Cmp Person", person, "name", for_update=True)
	check_caller(person)
	sessions = read_list(sessions)
	if not sessions:
		refuse(_("Choose a camp week."))
	if get_questions(person, sessions).keys() - set(read_list(confirmed)):
		# The answer to a request can end in a log, so it does not say what is asked.
		refuse(_("Something changed. Look at the notes again, tick what they ask, and try once more."))
	household = frappe.db.get_value("Cmp Person", person, "family")
	guardian = None if speaks_for_themselves(person) else get_guardian(household, person)
	cart = {
		"lines": [{"attendee": person, "session": session, "selection": selection} for session in sessions]
	}
	order = make_order(cart, order_key, DESK, guardian or person, household, is_staff=1)
	return [registration["name"] for registration in order["registrations"]]


def get_staff_registrations(filters: dict) -> list[frappe._dict]:
	"""The confirmed places on the staff that *filters* find, the first camp week first. The caller checks the right."""
	return frappe.get_all(
		"Cmp Registration",
		filters={**filters, "is_staff": 1, "status": CONFIRMED},
		fields=[
			"name",
			"attendee",
			"attendee_name",
			"household",
			"selection",
			"is_staff",
			"event",
			"event.title as session_title",
			"event.start_date as start_date",
			"event.end_date as end_date",
		],
		order_by="event.start_date, attendee_name, name",
	)


def check_caller(person: str) -> None:
	frappe.only_for("Camp Manager")
	frappe.has_permission("Cmp Registration", "create", throw=True)
	frappe.has_permission("Cmp Person", "read", doc=person, throw=True)


def read_list(names: str | list[str]) -> list[str]:
	"""Frappe sends a list as text."""
	return list(dict.fromkeys(frappe.parse_json(names) or []))


def get_questions(person: str, sessions: list[str]) -> dict[str, str]:
	"""{what the office has to confirm: the sentence that it ticks}."""
	camper = get_camper(person)
	questions = {}
	if not speaks_for_themselves(person):
		age = get_age(camper.birth_date)
		questions[UNDER_AGE] = (
			_("{0} counts as a child, and has no birth date in Campit. Take {0} anyway.").format(
				camper.first_name
			)
			if age is None
			else _("{0} is {1}. Take {0} anyway.").format(camper.first_name, age)
		)
	meetings = [row for row in find_meetings(person, sessions, as_staff=True) if not row.is_alike]
	if meetings:
		sentence = _("{0} must not collect {1}, and both would be in {2}.")
		sentences = [sentence.format(row.person_name, row.child_name, row.camp_weeks) for row in meetings]
		questions[RESTRICTION] = " ".join([*sentences, _("Take {0} anyway.").format(camper.first_name)])
	return questions


def describe_needs(selection: str) -> str:
	names = [
		_("{0} (adults only)").format(check_type.name) if check_type.adults_only else check_type.name
		for check_type in get_required_types(selection)
	]
	if not names:
		return _("{0} needs no staff check.").format(selection)
	return _("{0} needs: {1}.").format(selection, ", ".join(names))


def get_application_notes(person: str) -> list[str]:
	# Without the lock of hiring.get_newest, because this answers a GET.
	stage = frappe.db.get_value(
		"Cmp Form Response",
		{"person": person, "kind": APPLICATION},
		"stage",
		order_by="creation desc, name desc",
	)
	if stage != "Not Hired":
		return []
	return [_("The newest application of {0} is Not Hired.").format(get_camper(person).first_name)]


def get_check_notes(person: str, sessions: list[Document], selection: str) -> list[str]:
	"""A line for each staff check that keeps *person* from serving in one of *sessions*, and in which one when it is not
	each of them.
	"""
	checks = Checks([person])
	weeks = {}
	for session in sessions:
		for check in checks.get_states(person, selection, session.end_date):
			if check.state != DONE:
				weeks.setdefault((check.check_type, describe(check)), []).append(session.title)
	first_name = get_camper(person).first_name
	return [
		_("{0}, {1}: {2}.").format(first_name, check_type, state)
		if len(titles) == len(sessions)
		else _("{0}, {1}: {2} for {3}.").format(first_name, check_type, state, ", ".join(titles))
		for (check_type, state), titles in weeks.items()
	]


def get_overlap_notes(person: str, sessions: list[Document]) -> list[str]:
	"""A sentence for each other camp week on the same days in which *person* is, or would be."""
	first_name, events = get_camper(person).first_name, get_events(person)
	notes = []
	for number, session in enumerate(sessions):
		notes += [
			_("{0} is also in {1}, on the same days as {2}.").format(first_name, other.title, session.title)
			for other in get_overlaps(session, events)
			if other.name != session.name
		]
		notes += [
			_("{0} and {1} are on the same days.").format(other.title, session.title)
			for other in get_overlaps(session, [earlier.name for earlier in sessions[:number]])
		]
	return notes
