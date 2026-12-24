# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The shell of the staff app at /camp/staff: which jobs the signed-in user has now, and the photo of a camper.

Each tab has its methods in a file of its own. All of them ask `duty.check_duty` first.
"""

import frappe

from campit.cmp_camp.household import get_person
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_staff.duty import (
	COUNSELOR,
	DIRECTOR,
	GATE,
	JOBS,
	NURSE,
	get_checks_message,
	get_duty,
	get_hidden_children,
	lacks_check,
	refuse_camper,
)
from campit.photos import send_photo
from campit.sealed import sealed_request


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_staff_app() -> dict:
	"""{jobs, sessions, message}: the jobs that the signed-in user has now, {job: its camp weeks}, and what they read
	about their own staff checks, or None.

	A nurse and a Camp Manager work on without a check, and read here that one is missing.
	"""
	duties = {job: get_duty(job) for job in JOBS}
	sessions = {job: weeks for job, (weeks, _is_held_back) in duties.items() if weeks}
	is_incomplete = any(is_held_back for _weeks, is_held_back in duties.values()) or (
		not sessions.keys().isdisjoint((NURSE, DIRECTOR)) and lacks_check(get_person(frappe.session.user))
	)
	return {
		"jobs": list(sessions),
		"sessions": sessions,
		"message": get_checks_message() if is_incomplete else None,
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_camper_photo(person: str) -> None:
	"""The photo of a camper or a staff member, for whoever sees this person in one of their jobs."""
	if not is_shown(person):
		refuse_camper()
	send_photo(frappe.db.get_value("Cmp Person", person, "photo"))


def is_shown(person: str) -> bool:
	"""True when a screen of one of the user's jobs shows *person*.

	A counselor sees the confirmed campers of their camp week, because whoever writes down the swim levels has no
	cabin. The other jobs see everyone who registered for it.
	"""
	if person in get_hidden_children():
		return False
	if weeks := get_duty(COUNSELOR)[0]:
		camper = {"attendee": person, "event": ("in", get_names(weeks)), "is_staff": 0, "status": CONFIRMED}
		if frappe.db.exists("Cmp Registration", camper):
			return True
	weeks = {name for job in (GATE, NURSE, DIRECTOR) for name in get_names(get_duty(job)[0])}
	return bool(
		weeks and frappe.db.exists("Cmp Registration", {"attendee": person, "event": ("in", list(weeks))})
	)


def get_names(weeks: list[frappe._dict]) -> list[str]:
	return [week.name for week in weeks]


def get_own_campers(week: frappe._dict) -> list[str]:
	"""The registrations of the campers in the counselor's own cabin, for one of the weeks of `check_duty`.

	It leaves out a child from whom a pickup restriction keeps the user. Nobody without a cabin has a camper.
	"""
	if not week.cabin:
		return []
	own = {"event": week.name, "cabin": week.cabin, "is_staff": 0, "status": CONFIRMED}
	campers = frappe.get_all(
		"Cmp Registration", filters=own, fields=["name", "attendee"], order_by="attendee_name, name"
	)
	hidden = get_hidden_children()
	return [camper.name for camper in campers if camper.attendee not in hidden]
