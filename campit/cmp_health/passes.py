# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whose medicine is due, on which day and at which pass. The one answer for the Med Pass, the job that writes Missed,
the reports and Today.

A pass has a name, "Breakfast" or "10:30", and the times of the four meals stand in Cmp Settings. A dose belongs to the
day and the name of its pass, never to the time, or a new time for breakfast would allow a second dose. Each day goes
by the times that counted on it (campit/cmp_health/earlier_times.py).

These functions check nobody: the caller asks `duty.check_duty` first.
"""

from datetime import date, datetime, time, timedelta

import frappe
from frappe import N_
from frappe.utils import add_days, get_time, getdate, now_datetime

from campit.cmp_camp.on_site import SESSION_FIELDS, get_midnight, get_stays, is_day_session
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	ACCEPTED,
	RETURNED,
	STOPPED,
	TIMES,
	CmpMedication,
)
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import MISSED
from campit.cmp_health.doses import get_last
from campit.cmp_health.earlier_times import get_earlier_times

# {name: (its tick on a medicine, its time in Cmp Settings)}. The names stand in the keys of the doses for ever.
PASSES = {
	N_("Breakfast"): ("at_breakfast", "breakfast_time"),
	N_("Lunch"): ("at_lunch", "lunch_time"),
	N_("Dinner"): ("at_dinner", "dinner_time"),
	N_("Bedtime"): ("at_bedtime", "bedtime_time"),
}
# A pass opens this long before its time, and is late this long after it.
MARGIN = timedelta(minutes=60)
# So long what is late stands first on the screen, whatever the clock says.
SHOWN_LATE = timedelta(hours=24)
MEDICINE_FIELDS = (
	"name",
	"person",
	"registration",
	"registration.event as event",
	"registration.cabin as cabin",
	"medication_name",
	"dose",
	"route",
	"reason",
	"instructions",
	*TIMES,
	"other_time",
	"status",
	"first_dose_on",
	"stopped_on",
	"returned_on",
	"count_per_dose",
	"count_left",
)


def get_due(
	since: datetime,
	until: datetime,
	sessions: list[str] | None = None,
	medication: str | None = None,
	before_arrival: bool = False,
) -> list[frappe._dict]:
	"""Each dose that was or will be due from *since* to *until*, in *sessions* or in all camp weeks, or of *medication*
	alone, the first one first: {medicine, person, registration, event, cabin, day, pass_time, due_on, dose, came_on}.

	`medicine` has MEDICINE_FIELDS, and `dose` is the row that counts for this pass, or None while nobody recorded one.

	A medicine is due from its first dose at camp until it is stopped or given back, when the camper was here at the
	time of the pass or `is_here` says that they were expected. At a day camp only the passes within its hours are due.

	`came_on` is None, or when the camper came for whom the dose was one for their home. Such a dose is left out while it
	has no row. With *before_arrival* it is there too, because the gate can have written down the arrival too late.
	"""
	medicines = get_medicines(sessions, medication)
	weeks = get_weeks({medicine.event for medicine in medicines})
	stays = {}
	for stay in get_stays([medicine.registration for medicine in medicines], since):
		stays.setdefault(stay.registration, []).append(stay)

	days = get_days(getdate(since), getdate(until))
	due = [
		slot
		for medicine in medicines
		for slot in get_due_slots(medicine, weeks[medicine.event], stays.get(medicine.registration, []), days)
		if since <= slot.due_on <= until
	]
	add_doses(due, days)
	due = [slot for slot in due if before_arrival or slot.dose or not slot.came_on]
	return sorted(due, key=lambda slot: slot.due_on)


def get_missed(since: datetime, until: datetime, sessions: list[str] | None = None) -> list[frappe._dict]:
	"""The doses of `get_due` that nobody gave: the last row says Missed, or an hour went by without a row."""
	return [
		slot
		for slot in get_due(since, until, sessions)
		if (slot.dose.status == MISSED if slot.dose else is_late(slot))
	]


def get_medicines(sessions: list[str] | None, medication: str | None) -> list[frappe._dict]:
	"""The copies of the camp that belong to a pass. What a camper carries does not."""
	filters = {
		"registration": ("is", "set"),
		"status": ("in", (ACCEPTED, STOPPED, RETURNED)),
		"first_dose_on": ("is", "set"),
		"self_carry": 0,
	}
	if sessions is not None:
		filters["registration.event"] = ("in", sessions)
	if medication:
		filters["name"] = medication
	return frappe.get_all(
		"Cmp Medication", filters=filters, fields=list(MEDICINE_FIELDS), order_by="medication_name, name"
	)


def get_weeks(sessions: set[str]) -> dict[str, frappe._dict]:
	fields = ["name", "earlier_times", *(field.split(" as ")[1] for field in SESSION_FIELDS)]
	rows = frappe.get_all("Cmp Session", filters={"name": ("in", list(sessions))}, fields=fields)
	return {row.name: row for row in rows}


def get_week_on(week: frappe._dict, day: date) -> frappe._dict:
	"""*week* with the hours that counted on *day*."""
	return frappe._dict(week, **get_earlier_times(week, day))


def get_due_slots(
	medicine: frappe._dict, week: frappe._dict, stays: list[frappe._dict], days: list[date]
) -> list[frappe._dict]:
	first = get_first_due(medicine, week)
	ends = [moment for moment in (medicine.stopped_on, medicine.returned_on) if moment]
	end = min(ends, default=datetime.max)
	due = []
	for slot in get_slots(medicine, week, days):
		if not first <= slot.due_on < end:
			continue
		is_due = is_here(slot.due_on, stays, get_week_on(week, slot.day), slot.day == first.date())
		slot.came_on = (
			None if is_due else next((stay.start for stay in stays if stay.start > slot.due_on), None)
		)
		if is_due or slot.came_on:
			due.append(slot)
	return due


def get_slots(
	medicine: CmpMedication | frappe._dict, week: frappe._dict, days: list[date]
) -> list[frappe._dict]:
	"""The passes of *medicine* on *days* within the hours of the camp week *week*, whether the camper is here or not,
	the first one first."""
	slots = [
		frappe._dict(
			medicine=medicine,
			person=medicine.person,
			registration=medicine.registration,
			event=medicine.event,
			cabin=medicine.get("cabin"),
			day=day,
			pass_time=name,
			due_on=datetime.combine(day, moment),
		)
		for day in days
		for name, moment in get_pass_times(medicine, day).items()
		if is_in_hours(moment, get_week_on(week, day))
	]
	return sorted(slots, key=lambda slot: slot.due_on)


def get_pass_times(medicine: CmpMedication | frappe._dict, day: date) -> dict[str, time]:
	"""{name of the pass: its time} of *medicine* on *day*.

	When a family writes the time of a chosen meal as their own time too, they mean one dose. The nurse has accepted a
	copy of the camp with each dose that it has, so there both stay, whatever time the meal gets later.
	"""
	settings = frappe.get_cached_doc("Cmp Settings")
	earlier = get_earlier_times(settings, day)
	times = {}
	for name, (tick, field) in PASSES.items():
		if medicine.get(tick):
			moment = earlier.get(field, settings.get(field))
			# Midnight is a time too, here and below.
			is_empty = moment in (None, "")
			times[name] = get_time(settings.meta.get_field(field).default if is_empty else moment)
	if medicine.other_time not in (None, ""):
		own = get_time(medicine.other_time).replace(second=0, microsecond=0)
		if medicine.registration or own not in times.values():
			times[own.strftime("%H:%M")] = own
	return times


def get_first_due(medicine: CmpMedication | frappe._dict, week: frappe._dict) -> datetime:
	"""When the first dose at camp is due. The nurse chose a pass, and `first_dose_on` keeps the time that it had then. A
	new time in the settings moves the pass, so the one that is nearest to that time is meant.
	"""
	chosen = medicine.first_dose_on
	slots = get_slots(medicine, week, get_days(add_days(getdate(chosen), -1), add_days(getdate(chosen), 1)))
	return min((slot.due_on for slot in slots), key=lambda due_on: abs(due_on - chosen), default=chosen)


def is_in_hours(moment: time, week: frappe._dict) -> bool:
	"""False for a pass before or after the hours of a day camp, because the camper is at home then."""
	if not is_day_session(week):
		return True
	start, end = (
		None if value in (None, "") else get_time(value) for value in (week.start_time, week.end_time)
	)
	return (start is None or start <= moment) and (end is None or moment <= end)


def has_hours(week: frappe._dict) -> bool:
	"""False for a day camp without a start time: nobody knows whether a camper who came at nine should have had the
	dose of eight o'clock here, and most have had it at home."""
	return not is_day_session(week) or week.start_time not in (None, "")


def is_here(due_on: datetime, stays: list[frappe._dict], week: frappe._dict, is_first_day: bool) -> bool:
	"""Whether somebody with *stays* should have the dose of *due_on* here: they were here then, or they came later on
	that day, and the nurse chose this dose or one before it on that day as their first one at camp, they had been here
	before on that day, or the day camp had begun. Any other dose from before they came was one for their home.
	"""
	if any(stay.start <= due_on and (not stay.until or stay.until > due_on) for stay in stays):
		return True
	if not any(due_on < stay.start < get_midnight(due_on) for stay in stays):
		return False
	has_begun = is_day_session(week) and has_hours(week)
	morning = datetime.combine(due_on, time.min)
	return is_first_day or has_begun or any(stay.start <= due_on and stay.until > morning for stay in stays)


def add_doses(slots: list[frappe._dict], days: list[date]) -> None:
	doses = {}
	if slots:
		filters = {
			"medication": ("in", list({slot.medicine.name for slot in slots})),
			"dose_date": ("in", days),
			"pass_time": ("is", "set"),
		}
		doses = {(row.medication, row.dose_date, row.pass_time): row for row in get_last(filters)}
	for slot in slots:
		slot.dose = doses.get((slot.medicine.name, slot.day, slot.pass_time))


def is_late(slot: frappe._dict, now: datetime | None = None) -> bool:
	"""True for a dose that is an hour late, also when the job has written it as Missed since. One that the nurse
	corrected is settled, whatever she wrote, and one for the home of the camper is never late.
	"""
	if slot.dose:
		return slot.dose.status == MISSED and not slot.dose.corrects
	return not slot.came_on and slot.due_on + MARGIN < (now or now_datetime())


def get_days(first: date, last: date) -> list[date]:
	return [add_days(first, number) for number in range((last - first).days + 1)]


def get_label(name: str) -> str:
	"""The name of a pass in the language of the user."""
	return frappe._(name) if name in PASSES else name
