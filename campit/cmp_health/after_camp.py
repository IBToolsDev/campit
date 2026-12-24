# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the health center still has to finish when a camp week is over: medicines that nobody gave back, and visits that
nobody closed.

`medicines.give_back` and `visits.save_visit` finish them, and nothing else goes on after the last day.
"""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.on_site import get_on_site
from campit.cmp_health.campers import check_closing, note_read
from campit.cmp_health.doctype.cmp_health_visit.cmp_health_visit import OPEN
from campit.cmp_health.medicines import MEDICATION, WITH_CAMP
from campit.cmp_health.visits import VISIT
from campit.cmp_staff.duty import NURSE, get_current_roles, has_job
from campit.sealed import sealed_request


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_still_open() -> dict:
	"""{medicines: [{medication, medication_name, name, week, count_per_dose, count_left}], visits: [{visit, name, week,
	visit_on, modified, complaint}]} of the camp weeks that are over, for the nurse alone. Nobody counts a medicine
	without a count_per_dose.
	"""
	check_closing()
	note_read("campit.cmp_health.after_camp.get_still_open", [])
	medicines, visits = find_medicines(), find_visits()
	titles = get_titles({row.event for row in (*medicines, *visits)})
	return {
		"medicines": [
			{
				"medication": row.name,
				"medication_name": row.medication_name,
				"name": row.full_name,
				"week": titles.get(row.event),
				"count_per_dose": row.count_per_dose or None,
				"count_left": row.count_left if row.count_per_dose else None,
			}
			for row in medicines
		],
		"visits": [
			{
				"visit": row.name,
				"name": row.full_name,
				"week": titles.get(row.event),
				"visit_on": row.visit_on,
				"complaint": row.complaint,
				"modified": row.modified,
			}
			for row in visits
		],
	}


def count_still_open() -> int:
	"""How much waits for the signed-in user, who may be nobody that it is for. Then it is nothing."""
	if not has_job(NURSE, get_current_roles()):
		return 0
	return len(find_medicines()) + len(find_visits())


def find_medicines() -> list[frappe._dict]:
	"""Somebody who is still here after the last day still needs theirs."""
	rows = frappe.get_all(
		MEDICATION,
		filters={
			"status": ("in", WITH_CAMP),
			"self_carry": 0,
			"registration.event": ("in", get_past_weeks()),
		},
		fields=[
			"name",
			"registration",
			"registration.event as event",
			"medication_name",
			"person.full_name as full_name",
			"count_per_dose",
			"count_left",
		],
		order_by="person_name, creation",
	)
	return leave_out_here(rows)


def find_visits() -> list[frappe._dict]:
	"""Also one without a camp week, because no list of a camp week has it."""
	fields = [
		"name",
		"registration",
		"event",
		"person.full_name as full_name",
		"visit_on",
		"complaint",
		"modified",
	]
	rows = frappe.get_all(
		VISIT,
		filters={"status": OPEN},
		or_filters=[["event", "in", get_past_weeks()], ["event", "is", "not set"]],
		fields=fields,
		order_by="visit_on",
	)
	return leave_out_here(rows)


def leave_out_here(rows: list[frappe._dict]) -> list[frappe._dict]:
	here = {row.registration for row in get_on_site()} if rows else set()
	return [row for row in rows if row.registration not in here]


def get_past_weeks() -> list[str]:
	return frappe.get_all("Cmp Session", filters={"end_date": ("<", nowdate())}, pluck="name") or [""]


def get_titles(sessions: set[str | None]) -> dict[str, str]:
	filters = {"name": ("in", [name for name in sessions if name])}
	return dict(frappe.get_all("Cmp Session", filters=filters, fields=["name", "title"], as_list=True))
