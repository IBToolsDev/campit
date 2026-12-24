# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.pickup import get_restricted_children
from campit.cmp_camp.readiness import get_all_items, get_rows
from campit.cmp_camp.recipients import Subject, get_children, get_details
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CONFIRMED

SESSION, GROUP = "Session", "Group Reservation"
HOUSEHOLD, SEASON = "One Household", "Everyone This Season"
MISSING_FORMS = "Missing Forms"
# The field that says which one.
AUDIENCE_FIELDS = {
	SESSION: "event",
	GROUP: "group_reservation",
	HOUSEHOLD: "household",
	MISSING_FORMS: "event",
}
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
	if send_to == SESSION:
		return get_registered({"event": name})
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

	season = ("between", get_season(getdate()))
	sessions = frappe.get_all("Cmp Session", filters={"start_date": season}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_registered(filters: dict) -> list[Subject]:
	rows = frappe.get_all(
		"Cmp Registration",
		filters={**filters, "status": CONFIRMED},
		fields=["attendee", "household"],
		order_by="attendee_name, name",
	)
	return [Subject(row.attendee, row.household) for row in rows]


def get_unready(session: str | None) -> list[Subject]:
	"""Those who still have something to do for the camp week *session*. Without it, for each camp week that has not
	started, once the first thing is due in REMIND_DAYS.

	The guardians of the household that registered an adult read for one who has no address.
	"""
	filters = {"event": session} if session else {"event.start_date": (">", nowdate())}
	rows = get_rows({**filters, "status": CONFIRMED})
	items = get_all_items(rows)
	last_day = getdate(add_days(nowdate(), REMIND_DAYS))
	unready = []
	for row in rows:
		# What opens nowhere is not to do yet.
		days = [item["due_on"] for item in items[row.name] if item["state"] != DONE and item["opens"]]
		if days and (session or min(days) <= last_day):
			unready.append(row)

	people = [row.attendee for row in unready]
	children, details = get_children(people), get_details(people)
	return [
		Subject(row.attendee, row.household)
		if not row.household or row.attendee in children or details[row.attendee].primary_email
		else Subject(None, row.household)
		for row in unready
	]
