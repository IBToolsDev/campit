# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The table of the nurse on the first day: who is here or still to come, and which medicines wait for her answer.

campit/cmp_health/medicines.py has what she can do with them.
"""

import frappe
from frappe.utils import get_datetime, getdate, now_datetime

from campit.cmp_camp.on_site import get_stays, is_day_session
from campit.cmp_health.campers import describe_people, get_people, note_read
from campit.cmp_health.counts import count_medicines
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import get_version
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	ACCEPTED,
	REFUSED,
	RETURNED,
	STOPPED,
)
from campit.cmp_health.medicines import (
	MEDICATION,
	WITH_CAMP,
	get_first_doses,
	get_older_copies,
	is_unchanged,
)
from campit.cmp_health.passes import get_week_on, get_weeks, has_hours
from campit.cmp_staff.duty import NURSE, check_duty
from campit.health_form import MEDICATION_FIELDS, describe
from campit.sealed import sealed_request

ROW_FIELDS = (
	"name",
	"person",
	"registration",
	"registration.event as event",
	"family_medication",
	"status",
	*MEDICATION_FIELDS,
	"accepted_on",
	"first_dose_on",
	"count_per_dose",
	"count_left",
	"refusal_reason",
	"stop_reason",
	"modified",
)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_arrivals() -> dict:
	"""Everyone who is at camp or still to come today, with their medicines: {people: {person: describe_people},
	cards}. First who stays for the next camp week, then who is here, then who is expected, and last who left while the
	camp still has a medicine of theirs.

	`to_take_over` has the name and the dose of each medicine that the camp still has from the camp week before, and
	`changed` of those that the family changed or removed since, which nobody can take over. `has_to_accept` says that the
	nurse has to accept or refuse one, as the Med Pass counts it. `has_hours` is False at a day camp without a start time,
	where a dose shows only when the camper is here at its time.

	Those without a medicine are in the list too, because the nurse finds a camper by name when a bag has a medicine
	that nobody wrote down.
	"""
	weeks = check_duty(NURSE)
	note_read("campit.cmp_health.arrivals.get_arrivals", weeks)
	places = get_people(weeks)
	places += get_left(weeks, {place.registration for place in places})
	rows = frappe.get_all(
		MEDICATION,
		filters={"person": ("in", list({place.person for place in places}))},
		fields=list(ROW_FIELDS),
		order_by="creation, name",
	)
	by_person = {}
	for row in rows:
		by_person.setdefault(row.person, []).append(row)
	hours = get_weeks({week.name for week in weeks})
	counts = count_medicines([place.registration for place in places])
	older = get_older_copies(places, rows)

	def sort_older(registration: str) -> dict[str, list[dict]]:
		found = {"to_take_over": [], "changed": []}
		for copy in older.get(registration, []):
			words = {key: copy[key] for key in ("medication_name", "dose")}
			found["to_take_over" if is_unchanged(copy, rows) else "changed"].append(words)
		return found

	cards = [
		{
			**{key: place[key] for key in ("registration", "person", "event", "cabin", "is_staff")},
			"is_here": bool(place.arrived_on),
			"has_left": bool(place.has_left),
			"see_nurse": counts[place.registration]["see_nurse"],
			"has_to_accept": counts[place.registration]["to_accept"] > 0,
			"has_hours": has_hours(get_week_on(hours[place.event], getdate())),
			**sort_older(place.registration),
			**sort_medicines(
				place.registration,
				by_person.get(place.person, []),
				hours[place.event],
				bool(place.arrived_on),
			),
		}
		for place in places
	]
	return {
		"people": describe_people(place.person for place in places),
		"cards": sorted(cards, key=lambda card: not (card["to_take_over"] or card["changed"])),
	}


def get_left(weeks: list[frappe._dict], shown: set[str]) -> list[frappe._dict]:
	"""Who has left a camp week with nights and whose medicine the camp still keeps."""
	sessions = [week.name for week in weeks if not is_day_session(week)]
	kept = frappe.get_all(
		MEDICATION,
		filters={"registration.event": ("in", sessions), "status": ("in", WITH_CAMP), "self_carry": 0},
		pluck="registration",
		distinct=True,
	)
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"name": ("in", [name for name in kept if name not in shown])},
		fields=["name as registration", "attendee as person", "event", "cabin", "is_staff"],
		order_by="attendee_name, name",
	)
	since = min((get_datetime(week.start_date) for week in weeks), default=now_datetime())
	were_here = {stay.registration for stay in get_stays([row.registration for row in rows], since)}
	return [row.update(has_left=True) for row in rows if row.registration in were_here]


def sort_medicines(
	registration: str, rows: list[frappe._dict], week: frappe._dict, has_arrived: bool
) -> dict[str, list]:
	"""{to_accept, decided} of one *registration*, out of the *rows* of its person. A refusal counts until the nurse
	takes the medicine after all.
	"""
	copies = [row for row in rows if row.registration == registration]
	last = {copy.family_medication: copy for copy in copies}
	family = {row.name: row for row in rows if not row.registration}
	return {
		"to_accept": [
			describe_row(row, week, has_arrived) for row in family.values() if row.name not in last
		],
		"decided": [
			describe_copy(copy, family.get(copy.family_medication) if is_last else None, week, has_arrived)
			for copy in copies
			if (is_last := copy is last[copy.family_medication]) or copy.status != REFUSED
		],
	}


def describe_row(row: frappe._dict, week: frappe._dict, has_arrived: bool) -> dict:
	"""A medicine of the family that the nurse can accept, with the passes for its first dose at camp."""
	return {
		"medication": row.name,
		**describe(row),
		"modified": get_version(row.modified),
		"first_doses": get_first_doses(row, week, has_arrived),
	}


def describe_copy(
	copy: frappe._dict, row: frappe._dict | None, week: frappe._dict, has_arrived: bool
) -> dict:
	"""A medicine that the camp has or had, without a count when nobody counts it. `first_dose_on` is there while it
	lies ahead. `row` is the medicine of the family once the camp gives it no more, because the nurse can accept it
	again.
	"""
	is_ahead = copy.status == ACCEPTED and copy.first_dose_on and copy.first_dose_on > now_datetime()
	return {
		"medication": copy.name,
		**describe(copy),
		"status": copy.status,
		"first_dose_on": copy.first_dose_on if is_ahead else None,
		"count_per_dose": copy.count_per_dose or None,
		"count_left": copy.count_left if copy.count_per_dose else None,
		"why": copy.refusal_reason if copy.status == REFUSED else copy.stop_reason,
		"row": describe_row(row, week, has_arrived)
		if row and copy.status in (REFUSED, STOPPED, RETURNED)
		else None,
	}
