# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The running camp week of flow_tests/test_staff_app.py, with someone for each job, made with bench execute.

The flow user Camp Counselor is Micah, a parent who serves. Camp Gate Volunteer is Joel, who has no family in Campit,
Camp Nurse is Phoebe, and Camp Office is nobody's person, as in many offices.
"""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.staff import add_staff
from campit.cmp_staff.clearance import CHECK, get_required_types
from campit.tests.flow_camp import delete_where, make_week
from campit.tests.flow_users import add_person, check_site, get_user, get_users, remove_people
from campit.tests.people import make_household, make_person

COUNSELOR, GATE, NURSE = "Camp Counselor", "Camp Gate Volunteer", "Camp Nurse"
FAMILY = "Flowstaff"
WEEK = "Flow Staff Week"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {title: name} of the camp week, which began yesterday."""
	remove_all()
	frappe.db.set_single_value("Cmp Settings", "enable_health_center", 1)
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	week = make_week(WEEK, -1)
	people = {
		name: make_person(first_name, 30, last_name=FAMILY, user=get_user(name).name).name
		for name, first_name in ((COUNSELOR, "Micah"), (GATE, "Joel"), (NURSE, "Phoebe"))
	}
	child = make_person("Anna", 9, last_name=FAMILY).name
	make_household(FAMILY, {people[COUNSELOR]: ADULT, child: CHILD})
	for person in people.values():
		for check_type in get_required_types("Counselor"):
			cleared = {"status": "Cleared", "completed_on": add_days(nowdate(), -30)}
			frappe.get_doc(
				{"doctype": CHECK, "person": person, "check_type": check_type.name, **cleared}
			).insert()
	add_staff(people[COUNSELOR], [week.name], "Counselor", frappe.generate_hash(length=32), confirmed=[])
	return {WEEK: week.name}


def end_checks() -> None:
	"""The staff checks of all of them ended yesterday."""
	people = frappe.get_all("Cmp Person", filters={"last_name": FAMILY}, pluck="name")
	yesterday = add_days(nowdate(), -1)
	frappe.db.set_value(CHECK, {"person": ("in", people)}, "expires_on", yesterday)


def remove() -> None:
	"""Remove it, and make its users the people again whom the other flow tests know."""
	remove_all()
	frappe.db.set_single_value("Cmp Settings", "enable_health_center", 0)
	for name in (COUNSELOR, GATE):
		add_person(name, get_user(name))


def remove_all() -> None:
	check_site()
	people = frappe.get_all("Cmp Person", filters={"last_name": FAMILY}, pluck="name")
	delete_where(CHECK, {"person": ("in", people or ["none"])})
	delete_where("Cmp Registration", {"event.title": WEEK})
	remove_people(get_users(COUNSELOR, GATE, NURSE))
	delete_where("Cmp Household", {"family_name": FAMILY})
	delete_where("Cmp Person", {"last_name": FAMILY})
	delete_where("Cmp Session", {"title": WEEK})
