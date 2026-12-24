# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.delivery import EMAIL_CHANNEL
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.household import speaks_for_themselves
from campit.cmp_camp.pickup import get_restricted_children
from campit.cmp_camp.readiness import get_all_items, get_rows
from campit.cmp_camp.recipients import Subject, get_subject
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CONFIRMED

SESSION, STAFF, GROUP = "Session", "Staff of a Session", "Group Reservation"
HOUSEHOLD, SEASON = "One Household", "Everyone This Season"
MISSING_FORMS = "Missing Forms"
# The field that says which one.
AUDIENCE_FIELDS = {
	SESSION: "event",
	STAFF: "event",
	GROUP: "group_reservation",
	HOUSEHOLD: "household",
	MISSING_FORMS: "event",
}
# Session means the campers, and the staff have an audience of their own.
OF_A_SESSION = {SESSION: {"is_staff": 0}, STAFF: {"is_staff": 1}}
# Without its field, the audience is everyone of its kind.
MAY_BE_EVERY = (MISSING_FORMS,)
# How many days before the first missing form is due the camp starts to ask for it.
REMIND_DAYS = 28


def get_subjects(send_to: str, name: str | None) -> list[Subject]:
	"""Whom *send_to* means, for the session, group or household *name*. Of the registrations only the confirmed
	ones: nobody else comes.
	"""
	if send_to == HOUSEHOLD:
		return [Subject(None, name)]
	if send_to in OF_A_SESSION:
		return get_registered({"event": name, **OF_A_SESSION[send_to]})
	if send_to == MISSING_FORMS:
		return get_unready(name)
	if send_to == GROUP:
		leader = frappe.db.get_value("Cmp Group Reservation", name, "leader")
		campers = get_registered({"group_reservation": name})
		# A leader whom a pickup restriction keeps from one of the campers hears nothing about the group.
		is_kept = leader and not get_restricted_children(leader).isdisjoint(
			camper.person for camper in campers
		)
		return [*([Subject(leader, None)] if leader and not is_kept else []), *campers]

	if send_to != SEASON:
		raise NotImplementedError(send_to)
	season = ("between", get_season(getdate()))
	sessions = frappe.get_all("Cmp Session", filters={"start_date": season}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_registered(filters: dict) -> list[Subject]:
	rows = frappe.get_all(
		"Cmp Registration",
		filters={**filters, "status": CONFIRMED},
		fields=["attendee", "household", "is_staff"],
		order_by="attendee_name, name",
	)
	return [get_subject(row) for row in rows]


def get_unready(session: str | None) -> list[Subject]:
	"""Those who still have something to do for the camp week *session*. Without it, for each camp week that has not
	started, once the first thing is due in REMIND_DAYS and unless its families got an email about it today.
	"""
	filters = {"event": session} if session else {"event.start_date": (">", nowdate())}
	rows = get_rows({**filters, "status": CONFIRMED})
	told = set() if session else get_told_today()
	items = get_all_items(rows)
	last_day = getdate(add_days(nowdate(), REMIND_DAYS))
	unready = []
	for row in rows:
		# What opens nowhere is not to do yet.
		days = [item["due_on"] for item in items[row.name] if item["state"] != DONE and item["opens"]]
		if days and (session or (min(days) <= last_day and get_family_key(row) not in told)):
			unready.append(get_subject(row))
	return unready


def get_told_today() -> set[tuple[str, str]]:
	"""The `get_family_key` of each email about a camp week that went out today: a confirmation, a change, or a message
	of the office to the camp week or a group in it.
	"""
	filters = {
		"parenttype": "Communication",
		"link_doctype": ("in", ("Cmp Registration", "Cmp Message")),
		"creation": (">=", nowdate()),
	}
	links = frappe.get_all("Communication Link", filters=filters, pluck="link_name", distinct=True)
	messages = frappe.get_all(
		"Cmp Message",
		filters={"name": ("in", links), "channel": EMAIL_CHANNEL},
		fields=["send_to", "event", "group_reservation"],
	)
	rows = get_rows({"name": ("in", links)})
	for message in messages:
		if message.group_reservation:
			rows += get_rows({"group_reservation": message.group_reservation})
		elif message.event:
			rows += get_rows({"event": message.event, **OF_A_SESSION.get(message.send_to, {})})
	return {get_family_key(row) for row in rows}


def get_family_key(registration: frappe._dict) -> tuple[str, str]:
	"""Who reads about *registration*, and the camp week. Brothers and sisters have the same readers, and an adult on
	the staff reads alone.
	"""
	is_alone = registration.is_staff and speaks_for_themselves(registration.attendee)
	household = None if is_alone else registration.household
	return household or registration.attendee, registration.event
