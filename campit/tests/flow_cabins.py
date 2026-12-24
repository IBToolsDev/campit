# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp week of flow_staff_app.py with campers, two cabins and a schedule, for flow_tests/test_cabins.py.

Three sisters and their friend Zoe have no cabin yet. Flow Eagle has two beds, and the counselor Micah sleeps in Flow
Bear, which is for boys.
"""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import CHILD
from campit.office import register_camper
from campit.tests import flow_staff_app
from campit.tests.flow_camp import delete_where
from campit.tests.people import make_household, make_person

FAMILY = "Flowcabin"
EAGLE, BEAR = "Flow Eagle", "Flow Bear"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {title: name} of the camp week, which began yesterday."""
	remove_all()
	weeks = flow_staff_app.make()
	[week] = weeks.values()
	for name, values in ((EAGLE, {"gender": "Female", "capacity": 2}), (BEAR, {"gender": "Male"})):
		frappe.get_doc({"doctype": "Cmp Cabin", "room_name": name, **values}).insert()

	sisters = [make_person(name, 9, last_name=FAMILY, gender="Female") for name in ("Ada", "Beth", "Cleo")]
	zoe = make_person("Zoe", 10, last_name=FAMILY, gender="Female")
	make_household(FAMILY, {sister.name: CHILD for sister in sisters})
	make_household(f"{FAMILY} Hale", {zoe.name: CHILD})
	for person in (*sisters, zoe):
		# The camp week began yesterday, so the office gives a reason.
		order_key = frappe.generate_hash(length=32)
		register_camper(week, person.name, order_key, selection="Camper", override_reason="Came late")
	frappe.db.set_value("Cmp Registration", {"attendee": zoe.name}, "roommate_request", f"Ada {FAMILY}")
	micah = {"event": week, "is_staff": 1}
	frappe.db.set_value("Cmp Registration", micah, "cabin", BEAR)

	session = frappe.get_doc("Cmp Session", week)
	for day, description, audience, cabin in (
		(0, "Breakfast", "Everyone", None),
		(0, "Football", "Boys", None),
		(0, "Tea with Ruth", "Girls", None),
		(0, "Canoeing", "Cabin", BEAR),
		(0, "Archery", "Cabin", EAGLE),
		(1, "Night Hike", "Staff", None),
	):
		start = f"{add_days(nowdate(), day)} 08:00:00"
		line = {"start": start, "description": description, "audience": audience, "cabin": cabin}
		session.append("schedule", {**line, "end": f"{add_days(nowdate(), day)} 09:00:00", "place": "Lake"})
	session.save()
	return weeks


def move_zoe() -> None:
	"""Somebody else puts her into Flow Eagle."""
	frappe.db.set_value("Cmp Registration", {"attendee_name": f"Zoe {FAMILY}"}, "cabin", EAGLE)


def remove() -> None:
	remove_all()
	flow_staff_app.remove()


def remove_all() -> None:
	delete_where("Cmp Registration", {"event.title": flow_staff_app.WEEK})
	delete_where("Cmp Session", {"title": flow_staff_app.WEEK})
	delete_where("Cmp Cabin", {"room_name": ("in", (EAGLE, BEAR))})
	delete_where("Cmp Household", {"family_name": ("like", f"{FAMILY}%")})
	delete_where("Cmp Person", {"last_name": FAMILY})
