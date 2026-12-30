# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the gate, the cabins, Today and Season Close may know from the health center: who is there, how many medicines
someone has, and how much is left over from a camp week. Never a medicine, a complaint or an answer of a health form.

These functions check nobody: the caller asks `duty.check_duty` first.
"""

from collections import Counter

import frappe

from campit.cmp_camp.on_site import get_on_site
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import FOLLOW_UP
from campit.cmp_health.doctype.cmp_health_visit.cmp_health_visit import OPEN
from campit.cmp_health.doctype.cmp_medication.cmp_medication import ACCEPTED, STOPPED

MEDICATION = "Cmp Medication"


def get_people_in_health_center(sessions: list[str]) -> set[str]:
	"""Who of those that are at camp in *sessions* has an open visit of that camp week.

	A visit that nobody closed last summer must not say this summer that a missing child is with the nurse.
	"""
	here = {(row.person, row.event) for row in get_on_site(sessions)}
	filters = {"status": OPEN, "person": ("in", [person for person, _event in here])}
	visits = frappe.get_all("Cmp Health Visit", filters=filters, fields=["person", "event"])
	return {visit.person for visit in visits if (visit.person, visit.event) in here}


def count_medicines(registrations: list[str]) -> dict[str, dict]:
	"""{registration: {to_accept, with_nurse, see_nurse}}, of campers and of staff.

	`to_accept` counts what the family wrote down and the nurse has not yet accepted or refused for this camp week,
	`with_nurse` what she keeps until the camper goes home, and `see_nurse` says that her review has a question.
	"""
	people = frappe.get_all(
		"Cmp Registration", filters={"name": ("in", registrations)}, fields=["name", "attendee"], as_list=True
	)
	people = dict(people)
	medicines = frappe.get_all(
		MEDICATION,
		filters={"person": ("in", list(people.values()))},
		fields=[
			"name",
			"person",
			"registration",
			"family_medication",
			"status",
			"self_carry",
			"accepted_on",
			"returned_on",
		],
	)
	questions = frappe.get_all(
		"Cmp Health Profile",
		filters={"person": ("in", list(people.values())), "review_status": FOLLOW_UP},
		pluck="person",
	)
	return {
		registration: {
			**count(registration, [row for row in medicines if row.person == person]),
			"see_nurse": person in questions,
		}
		for registration, person in people.items()
	}


def count_left_with_nurse(sessions: list[str]) -> Counter:
	"""{camp week: how many medicines of *sessions* the nurse still has}."""
	filters = {"registration.event": ("in", sessions), "status": ("in", (ACCEPTED, STOPPED))}
	rows = frappe.get_all(
		MEDICATION, filters=filters, fields=["registration", "registration.event as event"], distinct=True
	)
	medicines = count_medicines([row.registration for row in rows])
	left = Counter()
	for row in rows:
		left[row.event] += medicines[row.registration]["with_nurse"]
	return +left


def count_open_visits(sessions: list[str]) -> Counter:
	"""{camp week: how many visits of *sessions* are still open}."""
	filters = {"status": OPEN, "event": ("in", sessions)}
	return Counter(frappe.get_all("Cmp Health Visit", filters=filters, pluck="event"))


def count(registration: str, medicines: list[frappe._dict]) -> dict[str, int]:
	"""Of one camper. A row of the family has no registration, and the nurse makes a copy of it for each camp week.

	What went on into another camp week with Take Over has no copy here any more. It matters when the arrival there is
	undone, because then the camper is back with this registration.
	"""
	went_on = {
		(row.family_medication, row.accepted_on)
		for row in medicines
		if row.accepted_on and row.registration != registration
	}
	answered = {
		row.family_medication
		for row in medicines
		if row.registration == registration and (row.family_medication, row.returned_on) not in went_on
	}
	return {
		"to_accept": sum(not row.registration and row.name not in answered for row in medicines),
		"with_nurse": sum(
			row.registration == registration
			and row.status in (ACCEPTED, STOPPED)
			and not row.self_carry
			and not row.returned_on
			for row in medicines
		),
	}
