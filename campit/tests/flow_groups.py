# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The church group of flow_tests/test_groups.py, next to the families of flow_camp.py.

Its camp week has two places, and the group holds both.
"""

import frappe

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.tests import flow_camp

CHURCH = "Flow Chapel"
GROUP_WEEK = f"{flow_camp.WEEK} Together"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {code, group}."""
	remove()
	flow_camp.make()
	week = flow_camp.make_week(GROUP_WEEK, 70, capacity=2)
	group = make_group(week, 2, organization=make_organization(CHURCH).name)
	return {"code": group.join_code, "group": group.name}


def remove() -> None:
	flow_camp.remove()
	for doctype, about in (
		("Cmp Group Reservation", {"title": ("like", f"{CHURCH}%")}),
		("Cmp Organization", {"organization_name": CHURCH}),
	):
		for name in frappe.get_all(doctype, filters=about, pluck="name"):
			frappe.delete_doc(doctype, name, force=True, delete_permanently=True)
