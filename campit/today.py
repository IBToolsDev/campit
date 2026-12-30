# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Today in the staff app (/camp/staff/today), and the same numbers as cards in the Camp workspace. For a Camp Manager.

Each number is counted by the function that the gate, the kitchen and the nurse ask too, and has the list behind it.
From the health center there is only which campers are there now and how many doses are missed: never whose dose, a
medicine or why somebody came. A confidential incident is in no answer of this file.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import get_fullname, getdate, now_datetime, nowdate

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_incident.cmp_incident import INCIDENT, OPEN
from campit.cmp_camp.on_site import CHECK_IN, get_expected, get_not_released, get_on_site
from campit.cmp_camp.required_forms import MISSING
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_camp.stays import WITHOUT_ADULT
from campit.cmp_health.counts import get_people_in_health_center
from campit.cmp_health.med_pass import get_shown
from campit.cmp_health.passes import SHOWN_LATE, is_late
from campit.cmp_money import account
from campit.cmp_staff.duty import (
	DIRECTOR,
	MANAGER_ROLE,
	check_duty,
	get_running_weeks,
	get_uncleared_staff,
	is_health_center_on,
)
from campit.incidents import URGENT
from campit.payment_mode import is_paid
from campit.sealed import sealed_request

REGISTRATION = "Cmp Registration"
# These cards show to a Camp Manager alone, and to nobody while the health center is off.
HEALTH_CARDS = ("Camp In the Health Center", "Camp Missed Doses")


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_today() -> dict:
	"""All of Today: {at, red, numbers}.

	`red` is what needs somebody now, {kind, rows}, the most urgent first. `numbers` are {key, count, rows} with the list
	behind each one. Of the health center `rows` has the campers alone, and `count` the staff too. For the missed doses
	`rows` is None, because only the nurse has the names.
	"""
	weeks = check_duty(DIRECTOR)
	movements, late = get_movements(weeks), get_late()
	with_nurse = get_in_health_center(weeks)
	lists = {**movements, **late, "health_center": [row for row in with_nurse if not row.is_staff]}
	lists = describe_lists(lists)
	incidents = get_open_incidents()

	numbers = {key: lists[key] for key in movements}
	numbers.update(incidents=incidents, forms_missing=get_forms_missing())
	if is_paid():
		numbers["balances"] = get_balances_due(movements["campers"] + movements["staff"])
	numbers = [{"key": key, "count": len(rows), "rows": rows} for key, rows in numbers.items()]
	if is_health_center_on():
		numbers += [
			{"key": "health_center", "count": len(with_nurse), "rows": lists["health_center"]},
			{"key": "missed_doses", "count": count_missed_doses(weeks), "rows": None},
		]
	red = {
		"incident": [incident for incident in incidents if incident["is_urgent"]],
		"still_here": lists["still_here"],
		"not_released": lists["not_released"],
		"checks": get_checks_missing(weeks),
		"staff_still_here": lists["staff_still_here"],
	}
	red = [{"kind": kind, "rows": rows} for kind, rows in red.items() if rows]
	return {"at": now_datetime(), "red": red, "numbers": numbers}


def get_movements(weeks: list[frappe._dict]) -> dict[str, list[frappe._dict]]:
	"""Who is at camp now, who still comes today, who came, who still has to leave today and who left, campers and staff,
	each with a registration, `is_staff` and what `describe_lists` needs for the time. For the app and the cards alike.
	"""
	here = get_on_site()
	going = get_going_home(weeks)
	return {
		"campers": [row for row in here if not row.is_staff],
		"staff": [row for row in here if row.is_staff],
		"to_come": get_expected([week.name for week in weeks]),
		"came": get_stays_of_today("arrived_on", get_came_filters()),
		"to_leave": [row for row in here if row.event in going],
		"left": get_stays_of_today("collected_at", get_left_filters()),
	}


def get_going_home(weeks: list[frappe._dict]) -> list[str]:
	"""The camp weeks of *weeks* whose people go home today, or should have gone before."""
	return [week.name for week in weeks if not week.has_nights or week.end_date <= getdate()]


def get_came_filters() -> dict:
	"""The stays that began today. An Undone one is none."""
	return {"arrived_on": ("Between", [nowdate(), nowdate()]), "status": ("in", [ON_SITE, RELEASED])}


def get_left_filters() -> dict:
	"""The stays that ended today at the gate, and not because the camper stayed on or because nobody wrote it down."""
	return {
		"collected_at": ("Between", [nowdate(), nowdate()]),
		"status": RELEASED,
		"notes": ("not in", list(WITHOUT_ADULT)),
	}


def get_stays_of_today(moment: str, filters: dict) -> list[frappe._dict]:
	fields = ["registration", "is_staff", f"{moment} as at"]
	return frappe.get_all(CHECK_IN, filters=filters, fields=fields)


def get_late() -> dict[str, list[frappe._dict]]:
	"""Who is still here after the end of their day or their camp week, with the staff apart, so that no child is lost
	among them, and the campers whom nobody released on an earlier day of a day camp.
	"""
	overdue, left_open = [row for row in get_on_site() if row.is_overdue], get_not_released()
	return {
		"still_here": [row for row in overdue if not row.is_staff],
		"not_released": [row for row in left_open if not row.is_staff],
		"staff_still_here": [row for row in overdue + left_open if row.is_staff],
	}


def get_in_health_center(weeks: list[frappe._dict]) -> list[frappe._dict]:
	sessions = [week.name for week in weeks]
	people = get_people_in_health_center(sessions)
	return [row for row in get_on_site(sessions) if row.person in people]


def count_missed_doses(weeks: list[frappe._dict]) -> int:
	"""How many doses the Med Pass shows as late to the nurse."""
	now = now_datetime()
	return sum(is_late(slot, now) for slot in get_shown(now - SHOWN_LATE, now, weeks))


def describe_lists(lists: dict[str, list[frappe._dict]]) -> dict[str, list[dict]]:
	"""The same lists in the words of the registrations, by name: {name, position, cabin, session_title, is_staff, at}."""
	registrations = frappe.get_all(
		REGISTRATION,
		filters={"name": ("in", list({row.registration for rows in lists.values() for row in rows}))},
		fields=["name", "attendee_name", "selection", "cabin", "event.title as session_title"],
	)
	registrations = {row.name: row for row in registrations}

	def describe(row: frappe._dict) -> dict:
		found = registrations[row.registration]
		return {
			"name": found.attendee_name,
			"position": found.selection if row.is_staff else None,
			"cabin": found.cabin,
			"session_title": found.session_title,
			"is_staff": bool(row.is_staff),
			"at": row.at or row.arrived_on,
		}

	return {key: sort_by_name(describe(row) for row in rows) for key, rows in lists.items()}


def sort_by_name(rows) -> list[dict]:
	return sorted(rows, key=lambda row: row["name"].casefold())


def get_checks_missing(weeks: list[frappe._dict]) -> list[dict]:
	"""The staff on duty whose checks are not complete, and never which check it is."""
	titles = {week.name: week.title for week in weeks}
	return [
		{"name": row.person_name, "position": row.position, "session_title": titles.get(row.event)}
		for row in get_uncleared_staff(list(titles))
	]


def get_open_incidents() -> list[dict]:
	"""The open incidents that are not confidential, the newest first, and nothing of what somebody wrote in them:
	{incident, incident_type, is_urgent, people, reporter, at}.
	"""
	incidents = frappe.get_list(
		INCIDENT,
		filters={"status": OPEN, "is_confidential": 0},
		fields=["name", "incident_type", "severity", "occurred_on", "event", "reported_by"],
		order_by="occurred_on desc, name desc",
		limit=0,
	)
	people = get_people_involved({incident.name: incident.event for incident in incidents})
	return [
		{
			"incident": incident.name,
			"incident_type": incident.incident_type,
			"is_urgent": incident.severity == URGENT,
			"people": people.get(incident.name, []),
			"reporter": get_fullname(incident.reported_by),
			"at": incident.occurred_on,
		}
		for incident in incidents
	]


def get_people_involved(incidents: dict[str, str | None]) -> dict[str, list[dict]]:
	"""{incident: [{name, cabin}]} of *incidents*, which have their camp week. A witness is not one of them."""
	rows = frappe.get_all(
		"Cmp Incident Person",
		filters={"parenttype": INCIDENT, "parent": ("in", list(incidents)), "role": "Involved"},
		fields=["parent", "person", "person_name", "person.full_name as full_name"],
		order_by="idx",
	)
	places = frappe.get_all(
		REGISTRATION,
		filters={"attendee": ("in", [row.person for row in rows if row.person]), "status": CONFIRMED},
		fields=["attendee", "event", "cabin"],
	)
	cabins = {(place.attendee, place.event): place.cabin for place in places}
	people = {}
	for row in rows:
		person = {
			"name": row.full_name or row.person_name,
			"cabin": cabins.get((row.person, incidents[row.parent])),
		}
		people.setdefault(row.parent, []).append(person)
	return people


def get_forms_missing() -> list[dict]:
	"""The campers who still need something before the camp week that starts next, also on its first day. Two that start
	on one day are both next.
	"""
	coming = {"event.start_date": (">=", nowdate()), "status": CONFIRMED, "is_staff": 0}
	fields = ["attendee_name as name", "event.title as session_title", "event.start_date as start_date"]
	first = frappe.get_all(
		REGISTRATION, filters=coming, fields=fields, order_by="event.start_date asc", limit=1
	)
	if not first:
		return []
	filters = {**coming, "event.start_date": first[0].start_date, "forms_status": MISSING}
	rows = frappe.get_all(REGISTRATION, filters=filters, fields=fields)
	return sort_by_name({"name": row.name, "session_title": row.session_title} for row in rows)


def get_balances_due(here: list[frappe._dict]) -> list[dict]:
	"""The families of *here* who still owe money, in a camp with payments: {name, household, balance}."""
	registrations = {"name": ("in", [row.registration for row in here]), "household": ("is", "set")}
	households = set(frappe.get_all(REGISTRATION, filters=registrations, pluck="household"))
	balances = account.get_balances(account.HOUSEHOLD, names=households)
	names = frappe.get_all(
		account.HOUSEHOLD, filters={"name": ("in", list(households))}, fields=["name", "family_name"]
	)
	return sort_by_name(
		{"name": row.family_name, "household": row.name, "balance": balances[row.name].balance}
		for row in names
		if row.name in balances and balances[row.name].balance > 0
	)


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_campers_card(filters: str | list | dict | None = None) -> dict:
	"""The number card of the campers at camp now. POST, because a number card asks with it."""
	return make_card("campers", get_here_filters(is_staff=0))


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_staff_card(filters: str | list | dict | None = None) -> dict:
	"""The staff at camp now."""
	return make_card("staff", get_here_filters(is_staff=1))


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_to_come_card(filters: str | list | dict | None = None) -> dict:
	"""Campers and staff who still come today."""
	return make_card("to_come", get_to_come_filters(), REGISTRATION)


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_came_card(filters: str | list | dict | None = None) -> dict:
	"""Campers and staff who came today."""
	return make_card("came", get_came_filters())


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_to_leave_card(filters: str | list | dict | None = None) -> dict:
	"""Campers and staff who are here and go home today."""
	going = get_going_home(get_running_weeks())
	return make_card("to_leave", get_here_filters(event=("in", going or [""])))


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_left_card(filters: str | list | dict | None = None) -> dict:
	"""Campers and staff who left today."""
	return make_card("left", get_left_filters())


def make_card(key: str, filters: dict, doctype: str = CHECK_IN) -> dict:
	"""The number of `get_movements` that *key* names, and the list behind it, which *filters* find."""
	frappe.has_permission(CHECK_IN, "read", throw=True)
	return {
		"value": len(get_movements(get_running_weeks())[key]),
		"fieldtype": "Int",
		"route": ["List", doctype],
		"route_options": filters,
	}


def get_here_filters(**more: int | tuple) -> dict:
	"""The open stays without those that a day camp left open on an earlier day."""
	left_open = [row.check_in for row in get_not_released()]
	return {"status": ON_SITE, **more, **({"name": ("not in", left_open)} if left_open else {})}


def get_to_come_filters() -> dict:
	"""Who still comes, or everyone but the others, whichever is shorter: the address of the list holds the names."""
	expected = get_expected([week.name for week in get_running_weeks()])
	names = [row.registration for row in expected]
	filters = {"event": ("in", list({row.event for row in expected}) or [""]), "status": CONFIRMED}
	others = frappe.get_all(REGISTRATION, filters={**filters, "name": ("not in", names)}, pluck="name")
	if others:
		filters["name"] = ("in", names) if len(names) < len(others) else ("not in", others)
	return filters


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_health_center_card(filters: str | list | dict | None = None) -> dict:
	"""How many are in the health center, without a list."""
	frappe.only_for(MANAGER_ROLE)
	return {"value": len(get_in_health_center(get_running_weeks())), "fieldtype": "Int"}


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_missed_doses_card(filters: str | list | dict | None = None) -> dict:
	"""How many doses are missed, without a list."""
	frappe.only_for(MANAGER_ROLE)
	return {"value": count_missed_doses(get_running_weeks()), "fieldtype": "Int"}


def has_card_permission(doc: Document, ptype: str = "read", user: str | None = None) -> bool:
	return doc.name not in HEALTH_CARDS or has_health_cards(user)


def get_card_query_conditions(user: str | None = None) -> str | None:
	names = ", ".join(frappe.db.escape(name) for name in HEALTH_CARDS)
	return None if has_health_cards(user) else f"`tabNumber Card`.name not in ({names})"


def has_health_cards(user: str | None) -> bool:
	"""False while the health center is off, and for whoever is no Camp Manager."""
	return is_health_center_on() and MANAGER_ROLE in frappe.get_roles(user)
