# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The church group of flow_tests/test_groups.py, next to the families of flow_camp.py.

Its camp week has two places, and the group holds both. The flow user Camp User leads it.
"""

import frappe

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.household import get_person
from campit.tests import flow_camp
from campit.tests.flow_users import get_user

CHURCH = "Flow Chapel"
GROUP_WEEK = f"{flow_camp.WEEK} Together"
LEADER = "Camp User"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {code, group}."""
	remove()
	flow_camp.make()
	week = flow_camp.make_week(GROUP_WEEK, 70, capacity=2)
	leader = get_person(get_user(LEADER).name)
	group = make_group(week, 2, organization=make_organization(CHURCH).name, leader=leader)
	return {"code": group.join_code, "group": group.name}


def join(group: str) -> None:
	"""Anna registers with *group*."""
	week = frappe.db.get_value("Cmp Group Reservation", group, "event")
	anna = frappe.get_doc("Cmp Person", {"last_name": flow_camp.FAMILY, "first_name": "Anna"})
	make_registration(frappe.get_doc("Cmp Session", week), anna, group_reservation=group)


def remove() -> None:
	flow_camp.remove()
	for doctype, about in (
		("Cmp Group Reservation", {"title": ("like", f"{CHURCH}%")}),
		("Cmp Organization", {"organization_name": CHURCH}),
	):
		for name in frappe.get_all(doctype, filters=about, pluck="name"):
			frappe.delete_doc(doctype, name, force=True, delete_permanently=True)
