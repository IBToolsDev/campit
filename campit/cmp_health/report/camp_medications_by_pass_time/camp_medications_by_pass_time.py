# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who takes which medicine at which pass of one camp week, to fill the boxes from. What a camper takes when they need it
or carries themselves comes last.

What the nurse has not accepted yet stands there too, so that it is not forgotten on the first evening.
"""

import frappe
from frappe import _
from frappe.utils import format_time, getdate

from campit.cmp_camp.reports import get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.doctype.cmp_medication.cmp_medication import ACCEPTED
from campit.cmp_health.doses import show
from campit.cmp_health.passes import get_label, get_pass_times, get_week_on, get_weeks, is_in_hours
from campit.cmp_health.reports import make_columns
from campit.cmp_health.sheets import read_medicines
from campit.cmp_staff.duty import require_health_center


def execute(filters: dict | None = None):
	frappe.only_for("Camp Health")
	require_health_center()
	# One camp week: the chosen one, or else the next.
	sessions = dict(list(get_sessions((filters or {}).get("session")).items())[:1])
	places = [
		frappe._dict(person=row.attendee, registration=row.name, cabin=row.cabin, event=row.event)
		for row in get_registrations(sessions, ["cabin"], CONFIRMED)
	]
	weeks = get_weeks(set(sessions))
	medicines = read_medicines(places)
	found = [
		row
		for place in places
		for medicine in medicines.get(place.person, [])
		if medicine.status == ACCEPTED or not medicine.registration
		for row in get_rows(medicine, place, weeks[place.event])
	]
	# In one cabin they stand by name already.
	found.sort(key=lambda row: (*row[0], not row[1]["cabin"], row[1]["cabin"] or ""))
	data = [row for _order, row in found]
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	return make_columns(
		[
			("pass_time", _("Pass"), "Data", None, 150),
			("time", _("Time"), "Data", None, 80),
			("cabin", _("Cabin"), "Link", "Cmp Cabin", 120),
			("person", _("Name"), "Link", "Cmp Person", 170),
			("medicine", _("Medicine"), "Data", None, 200),
			("dose", _("Dose"), "Data", None, 120),
			("route", _("How It Is Given"), "Data", None, 130),
			("instructions", _("Instructions"), "Data", None, 240),
			("count_left", _("Count Left"), "Data", None, 100),
			("status", _("Status"), "Data", None, 110),
		]
	)


def get_rows(medicine: frappe._dict, place: frappe._dict, week: frappe._dict) -> list[tuple[tuple, dict]]:
	"""(its order, a row) for each pass of *medicine* at camp, today or on the first day of a camp week that is still to
	come, and one for what belongs to no pass.
	"""
	if medicine.self_carry:
		passes = [((2,), _("Carries It Themselves"), None)]
	else:
		day = max(getdate(), week.start_date)
		passes = [
			((0, moment), get_label(name), moment)
			for name, moment in get_pass_times(medicine, day).items()
			if is_in_hours(moment, get_week_on(week, day))
		]
		if medicine.is_prn:
			passes.append(((1,), _("Only When Needed"), None))
	facts = {
		"cabin": place.cabin,
		"person": place.person,
		"medicine": medicine.medication_name,
		"dose": medicine.dose,
		"route": _(medicine.route) if medicine.route else None,
		"instructions": "; ".join(
			text for text in (medicine.instructions, medicine.prn_instructions) if text
		),
		"count_left": show(medicine.count_left) if medicine.count_per_dose else None,
		"status": _(medicine.status) if medicine.registration else _("Not accepted yet"),
	}
	return [
		(order, {"pass_time": label, "time": format_time(moment, "HH:mm") if moment else None, **facts})
		for order, label, moment in passes
	]
