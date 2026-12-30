# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paper of the nurse. The Health Sheet is the whole health form of someone. The MAR Sheet has each dose that somebody
recorded and an empty box for each that nobody did, so that she can go on with a pen when the network fails.

Each prints for one person, or for everyone of a camp week in one document, because Frappe prints at most 100 records at
once. Frappe opens a print format to whoever reads the record, and takes any format with any record, so both functions ask
for Camp Health by themselves.
"""

from datetime import date, datetime

import frappe
from frappe import _
from frappe.utils import add_days, format_date, get_fullname, getdate, now_datetime, nowdate

from campit.cmp_camp.on_site import get_on_site, is_day_session
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.as_needed import get_permission
from campit.cmp_health.campers import get_phones
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import CONTACTS, DETAILS
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	REFUSED,
	TIMES,
	get_camp_answers,
	get_medications,
)
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import MISSED
from campit.cmp_health.doses import DOSE, get_chains
from campit.cmp_health.flags import get_flags
from campit.cmp_health.passes import get_days, get_first_due, get_label, get_pass_times, get_slots, get_weeks
from campit.cmp_staff.duty import require_health_center
from campit.photos import embed_photos
from campit.sealed import sealed_request

SESSION, REGISTRATION = "Cmp Session", "Cmp Registration"
PROFILE, MEDICATION = "Cmp Health Profile", "Cmp Medication"
# So many days stand side by side before the grid of a medicine goes on below.
DAYS_IN_A_ROW = 7
# What the Health Sheet shows in its own way: whom to call, without anyone who must not collect the child, the medicines,
# and what the head of the sheet says.
SHOWN_APART = {
	"person",
	"person_name",
	"confirmed_by_family_on",
	"review_status",
	"reviewed_by",
	"reviewed_on",
	"reviewed_facts",
	*(field for contact in CONTACTS for field in contact),
}
# Without an answer to one of these, nobody may take it for a No.
QUESTIONS = {*DETAILS, "otc_permission", "immunizations_up_to_date"}
MEDICINE_FIELDS = (
	"name",
	"person",
	"registration",
	"family_medication",
	"medication_name",
	"dose",
	"route",
	"reason",
	"instructions",
	*TIMES,
	"other_time",
	"is_prn",
	"prn_instructions",
	"self_carry",
	"status",
	"first_dose_on",
	"count_received",
	"count_per_dose",
	"count_left",
	"refusal_reason",
	"stopped_on",
	"stop_reason",
	"returned_on",
)


@sealed_request
def get_camp_health_sheets(doctype: str, name: str) -> dict:
	"""{at, sheets, without_form} of the health form *name*, or of everyone in the camp week *name*, by last name.

	`without_form` names those of the camp week of whom the camp has no health form at all.
	"""
	frappe.only_for("Camp Health")
	places = find_places(doctype, name, PROFILE)
	people = describe(places)
	forms = frappe.get_all(PROFILE, {"person": ("in", list(people))}, ["person", "name"], as_list=True)
	forms = dict(forms)
	places.sort(key=lambda place: (people[place.person].last_name or "", people[place.person].full_name))
	return {
		"at": now_datetime(),
		"sheets": [
			{
				"place": place,
				"person": people[place.person],
				"phones": get_phones(place.person),
				"medicines": get_family_medicines(place.person),
				**read_form(forms[place.person]),
			}
			for place in places
			if place.person in forms
		],
		"without_form": [people[place.person].full_name for place in places if place.person not in forms],
	}


@sealed_request
def get_camp_mar_sheets(doctype: str, name: str) -> dict:
	"""{at, sheets} of the camper with the medicine *name*, or of everyone in the camp week *name* who has a medicine or
	got one, cabin by cabin like the Med Pass.
	"""
	frappe.only_for("Camp Health")
	require_health_center()
	places = find_places(doctype, name, MEDICATION)
	registrations = [place.registration for place in places if place.registration]
	if not registrations and doctype != SESSION:
		frappe.throw(_("This camper has no place in a camp week, so there is no day for a dose."))
	medicines, doses = read_medicines(places), {}
	signs = get_signs({place.event for place in places})
	for chain in get_chains({"registration": ("in", registrations)}):
		doses.setdefault(chain[0].person, []).append(chain)
	places = [place for place in places if place.person in medicines or place.person in doses]
	people = describe(places)
	weeks = get_weeks({place.event for place in places})
	here = {row.registration for row in get_on_site()}
	places.sort(key=lambda place: (not place.cabin, place.cabin or "", people[place.person].full_name))
	return {
		"at": now_datetime(),
		"sheets": [
			{
				"place": place,
				"person": people[place.person],
				"permission": get_permission(place.person),
				**make_mar(
					get_days_here(weeks[place.event], place.registration in here),
					medicines.get(place.person, []),
					doses.get(place.person, []),
					signs,
				),
			}
			for place in places
		],
	}


def find_places(doctype: str, name: str, record: str) -> list[frappe._dict]:
	"""Whom the paper is about: [{person, registration, event, title, start_date, end_date, cabin}]. That is everyone with a
	confirmed place in the camp week *name*, or the person of *name*, a *record*, with the camp week of a medicine that the
	camp has, or else with the first one that is not over.
	"""
	if doctype not in (SESSION, record):
		frappe.throw(_("Open the camp week, and print it from there."))
	filters = {"status": CONFIRMED, "event": name}
	if doctype == record:
		person = frappe.db.get_value(record, name, "person")
		filters = {"status": CONFIRMED, "attendee": person, "event.end_date": (">=", nowdate())}
		if record == MEDICATION and (place := frappe.db.get_value(record, name, "registration")):
			filters = {"name": place}
	places = frappe.get_all(
		REGISTRATION,
		filters=filters,
		fields=[
			"name as registration",
			"attendee as person",
			"event",
			"event.title as title",
			"event.start_date as start_date",
			"event.end_date as end_date",
			"cabin",
		],
		order_by="event.start_date, name",
	)
	if doctype == SESSION:
		return places
	return places[:1] or [frappe._dict(person=person)]


def describe(places: list[frappe._dict]) -> dict[str, frappe._dict]:
	"""{person: their name, photo, age and `flags`, what the camp must know about allergies}."""
	people = frappe.get_all(
		"Cmp Person",
		filters={"name": ("in", [place.person for place in places])},
		fields=["name", "full_name", "last_name", "photo", "birth_date", "age", "gender"],
	)
	photos = embed_photos(person.photo for person in people)
	start = min((place.start_date for place in places if place.start_date), default=None)
	flags = get_flags([person.name for person in people], start)
	for person in people:
		person.update(photo=photos.get(person.photo), flags=flags[person.name])
	return {person.name: person for person in people}


def read_form(name: str) -> dict:
	"""{form, sections, changes} of the health form *name*. `sections` are [{label, facts: [{label, value}]}] in the order
	of the form: each answer, and each question without one. An attached file is only named, because it stays in Campit.
	"""
	form = frappe.get_doc(PROFILE, name)
	sections = [{"label": None, "facts": []}]
	for field in form.meta.fields:
		if field.fieldtype == "Section Break" and field.label:
			sections.append({"label": _(field.label), "facts": []})
		if field.fieldname in SHOWN_APART or field.fieldtype in ("Section Break", "Column Break", "HTML"):
			continue
		value = form.get(field.fieldname)
		if value and field.fieldtype == "Attach":
			value = _("On file")
		elif value and field.fieldtype == "Select":
			value = _(value)
		elif not value and field.fieldname in QUESTIONS:
			value = _("Not answered")
		if value:
			sections[-1]["facts"].append({"label": _(field.label), "value": value})
	return {
		"form": form,
		"sections": [section for section in sections if section["facts"]],
		"changes": form.get_changes(),
	}


def get_family_medicines(person: str) -> list[frappe._dict]:
	"""What the family wrote down, with `times` in words and `camp`, what the nurse decided about it."""
	answers = get_camp_answers(person)
	medicines = get_medications(person, list(MEDICINE_FIELDS))
	for medicine in medicines:
		medicine.update(times=get_times(medicine), camp=answers.get(medicine.name))
	return medicines


def get_times(medicine: frappe._dict) -> list[str]:
	times = [get_label(name) for name in get_pass_times(medicine, getdate())]
	return [*times, _("Only When Needed")] if medicine.is_prn else times


def read_medicines(places: list[frappe._dict]) -> dict[str, list[frappe._dict]]:
	"""{person: the medicines for their camp week}: the copies of the camp, and what the nurse still has to accept, which
	has no `registration`.
	"""
	registrations = {place.person: place.registration for place in places}
	rows = frappe.get_all(
		MEDICATION,
		filters={"person": ("in", list(registrations))},
		fields=list(MEDICINE_FIELDS),
		order_by="medication_name, name",
	)
	found = {}
	for person, registration in registrations.items():
		own = [row for row in rows if row.person == person]
		copies = [row for row in own if registration and row.registration == registration]
		answered = {row.family_medication for row in copies}
		waiting = [row for row in own if not row.registration and row.name not in answered]
		if copies or waiting:
			found[person] = [*copies, *waiting]
	return found


def get_signs(events: set[str]) -> dict[str, str]:
	"""{user: the initials of everyone who recorded a dose for a registration of *events*, also in a camp week from which
	it was moved}, the first one first. Two with the same ones get a number, and each sheet of a camp week has the same.
	"""
	signs = {}
	doses = frappe.get_all(
		DOSE,
		filters={"registration.event": ("in", list(events))},
		fields=["owner", "status", "corrects"],
		order_by="creation, name",
	)
	for user in dict.fromkeys(dose.owner for dose in doses if not is_from_job(dose)):
		initials = "".join(part[0] for part in get_fullname(user).split()).upper()
		same = sum(sign.rstrip("0123456789") == initials for sign in signs.values())
		signs[user] = f"{initials}{same + 1}" if same else initials
	return signs


def get_days_here(week: frappe._dict, is_here: bool) -> frappe._dict:
	"""*week* until tomorrow for somebody whom nobody has fetched after its last day, because they still need their
	medicine.
	"""
	if not is_here or is_day_session(week) or week.end_date >= getdate():
		return week
	return frappe._dict(week, end_date=add_days(getdate(), 1))


def is_from_job(dose: frappe._dict) -> bool:
	"""True for a Missed that the hourly job wrote and nobody else."""
	return dose.status == MISSED and not dose.corrects


def make_mar(
	week: frappe._dict,
	medicines: list[frappe._dict],
	doses: list[list[frappe._dict]],
	signs: dict[str, str],
) -> dict:
	"""The sheet of one camper for *week*, with *doses* from `get_chains`: {grids, refused, as_needed, given, notes, signs}.

	`grids` are the medicines with a pass, `as_needed` those that the camper takes when they need them or carries, and
	`given` each dose outside a pass. A dose is a list of its rows, the first one first, and each row has `sign`, the
	initials of who wrote it, and `note`, the number of a line in `notes`. `signs` are {initials: name}.
	"""
	notes = []
	for chain in doses:
		for row in chain:
			row.sign = None if is_from_job(row) else signs[row.owner]
		if chain[0].pass_time:
			add_notes(chain, notes)
	taken = [medicine for medicine in medicines if medicine.status != REFUSED]
	return {
		"grids": [
			grid
			for medicine in taken
			if (grid := make_grid(medicine, week, [c for c in doses if c[0].medication == medicine.name]))
		],
		"refused": [medicine for medicine in medicines if medicine.status == REFUSED],
		"as_needed": [medicine for medicine in taken if medicine.is_prn or medicine.self_carry],
		"given": [chain for chain in doses if not chain[0].pass_time],
		"notes": notes,
		"signs": {row.sign: get_fullname(row.owner) for chain in doses for row in chain if row.sign},
	}


def add_notes(chain: list[frappe._dict], notes: list[str]) -> None:
	"""Why a dose was not given and why it was corrected do not fit into a box, so they stand below under a number."""
	for row in chain:
		why = row.correction_reason or row.reason
		if not why:
			continue
		notes.append(
			_("{0}, {1}, {2}: {3}. {4}").format(
				format_date(row.dose_date, "EEE d"),
				get_label(row.pass_time),
				row.medication_name,
				_("Corrected to {0}").format(_(row.status)) if row.corrects else _(row.status),
				why,
			)
		)
		row.note = len(notes)


def make_grid(medicine: frappe._dict, week: frappe._dict, doses: list[list[frappe._dict]]) -> dict | None:
	"""{medicine, tables: [{days, passes: [{label, cells}]}]} with a row for each pass and a column for each day, or
	None for a medicine that belongs to no pass. The days begin before the camp week for somebody who came on the evening
	before and gets a dose.

	A cell is {is_due, dose}. It is not due before the first dose at camp, after the last one, and at a day camp outside its
	hours: a box there would ask for a dose that nobody should give.
	"""
	recorded = {(chain[0].dose_date, chain[0].pass_time): chain for chain in doses if chain[0].pass_time}
	first, last = week.start_date, max([week.end_date, *(day for day, _pass in recorded)])
	if medicine.first_dose_on and getdate(medicine.first_dose_on) == add_days(first, -1):
		first = add_days(first, -1)
	days = get_days(min([first, *(day for day, _pass in recorded)]), last)
	due = get_due_boxes(medicine, week, get_days(first, last))
	names = sorted({name for _day, name in [*due, *recorded]}, key=lambda name: get_order(name, medicine))
	if not names:
		return None
	tables = []
	for first in range(0, len(days), DAYS_IN_A_ROW):
		shown = days[first : first + DAYS_IN_A_ROW]
		passes = [
			{
				"label": get_label(name),
				"cells": [{"is_due": (day, name) in due, "dose": recorded.get((day, name))} for day in shown],
			}
			for name in names
		]
		tables.append({"days": shown, "passes": passes})
	return {"medicine": medicine, "tables": tables}


def get_due_boxes(medicine: frappe._dict, week: frappe._dict, days: list[date]) -> set[tuple[date, str]]:
	"""Each (day, pass) for which *medicine* gets a box. What nobody has accepted yet gets one at each pass."""
	if medicine.self_carry or (medicine.registration and not medicine.first_dose_on):
		return set()
	first = get_first_due(medicine, week) if medicine.registration else datetime.min
	ends = [moment for moment in (medicine.stopped_on, medicine.returned_on) if moment]
	end = min(ends, default=datetime.max)
	return {
		(slot.day, slot.pass_time) for slot in get_slots(medicine, week, days) if first <= slot.due_on < end
	}


def get_order(name: str, medicine: frappe._dict) -> tuple:
	"""The passes in the order of the day. One that the settings have moved away since stands last."""
	moment = get_pass_times(medicine, getdate()).get(name)
	return (moment is None, moment, name)
