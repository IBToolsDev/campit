# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whole camp days of flow_tests/test_camp_day.py, made with bench execute: the families of flow_gate.py in a camp week
with nights that begins today, and in a day camp.

Micah is the counselor of Ben and Sam. Sam and Leo bring a medicine for the pass that comes next. The judge has kept
Tom from his children Sam and Zoe since they registered.
"""

from datetime import timedelta

import frappe
from frappe.utils import add_days, now_datetime, nowdate

from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.tests import flow_cabin, flow_gate, flow_nurse
from campit.tests.flow_cabin import CABIN, INCIDENT
from campit.tests.flow_camp import delete_where
from campit.tests.flow_staff_app import WEEK
from campit.tests.flow_users import get_users

SESSION, REGISTRATION = "Cmp Session", "Cmp Registration"
MEDICINE = "Cetirizine"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns what `flow_gate.make` returns, and the label of the pass that comes next."""
	remove_all()
	campers = flow_gate.make()
	frappe.db.set_single_value("Cmp Settings", "phone", "+1 555 010 0100")
	frappe.db.set_value(SESSION, campers[WEEK], "start_date", nowdate())
	# The next pass is within the hours of the day camp, whenever the test runs.
	hours = {"start_time": "00:00:00", "end_time": "23:59:59"}
	frappe.db.set_value(SESSION, campers[flow_gate.DAY_CAMP], hours)

	frappe.get_doc({"doctype": "Cmp Cabin", "room_name": CABIN}).insert()
	flow_cabin.set_cabin(CABIN)
	for name in ("Ben", "Sam"):
		frappe.db.set_value(REGISTRATION, campers[name], "cabin", CABIN)

	field, label = flow_nurse.set_pass(now_datetime() + timedelta(minutes=10))
	for name in ("Sam", "Leo"):
		medicine = {"medication_name": MEDICINE, "dose": "1 tablet", "at_dinner": 0, field: 1}
		make_medication(get_person(campers[name]), **medicine)
	tom = frappe.db.get_value("Cmp Person", {"first_name": "Tom", "last_name": "Flowriver"})
	for name in ("Sam", "Zoe"):
		restrict(get_person(campers[name]), restricted_person=tom, description="Their father, in a blue car")
	return {**campers, "label": label}


def get_person(registration: str) -> str:
	return frappe.db.get_value(REGISTRATION, registration, "attendee")


def begin_pass(label: str) -> None:
	"""The time of the pass *label* has come."""
	flow_nurse.set_pass(now_datetime(), label)


def begin_last_day() -> None:
	"""The camp week goes home today, after one night."""
	days = {"start_date": add_days(nowdate(), -1), "end_date": nowdate()}
	frappe.db.set_value(SESSION, {"title": WEEK}, days)


def begin_next_day() -> None:
	"""All that happened at the day camp was yesterday."""
	for stay in frappe.get_all(
		CHECK_IN, filters={"event.title": flow_gate.DAY_CAMP}, fields=["name", "arrived_on", "collected_at"]
	):
		times = {"arrived_on": add_days(stay.arrived_on, -1)}
		if stay.collected_at:
			times["collected_at"] = add_days(stay.collected_at, -1)
		frappe.db.set_value(CHECK_IN, stay.name, times)


def remove() -> None:
	remove_all()
	frappe.db.set_single_value("Cmp Settings", "phone", None)
	flow_nurse.reset_passes()
	flow_gate.remove()


def remove_all() -> None:
	"""What the nurse and the counselor wrote down, before the people of it go."""
	delete_where(INCIDENT, {"reported_by": ("in", get_users())})
	for doctype in ("Cmp Medication Dose", "Cmp Health Visit"):
		delete_where(doctype, {"person.last_name": ("in", flow_gate.FAMILIES)})
	delete_where("Cmp Cabin", {"room_name": CABIN})
