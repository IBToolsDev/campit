# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The household of flow_tests/test_family.py, made with bench execute.

The flow user Camp Family is Grace, the guardian of Noah, and the flow user Camp Counselor is Peter, an Other
Adult in the house. The flow user New Family is nobody yet, and Noah after `give_noah_a_login`.
"""

import frappe

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import OTHER_ADULT
from campit.tests.flow_users import (
	NEW_FAMILY,
	add_person,
	check_site,
	delete,
	get_user,
	get_users,
	remove_people,
)
from campit.tests.people import make_household, make_person

FAMILY = "Flowhouse"
PARENT, LODGER = "Camp Family", "Camp Counselor"


def make() -> None:
	"""Make the household anew."""
	remove_all()
	parent = get_user(PARENT)
	grace = make_person(
		"Grace",
		40,
		last_name=FAMILY,
		user=parent.name,
		primary_email=parent.email,
		primary_phone="+1 555 010 0110",
	)
	peter = make_person("Peter", 25, last_name=FAMILY, user=get_user(LODGER).name)
	noah = make_person("Noah", 10, last_name=FAMILY, gender="Male")
	make_household(FAMILY, {grace.name: ADULT, peter.name: OTHER_ADULT, noah.name: CHILD})


def give_noah_a_login() -> None:
	"""The office connects Noah with an account of his own."""
	noah = frappe.get_doc("Cmp Person", {"first_name": "Noah", "last_name": FAMILY})
	noah.user = get_user(NEW_FAMILY).name
	noah.save()


def remove() -> None:
	"""Remove it, and make its users the people again whom the other flow tests know."""
	remove_all()
	for name in (PARENT, LODGER):
		add_person(name, get_user(name))


def remove_all() -> None:
	"""Remove the household with whom and what the tests added, and the people whom its users are elsewhere."""
	check_site()
	for name in frappe.get_all(
		"Cmp Communication Consent", filters={"person.last_name": FAMILY}, pluck="name"
	):
		delete("Cmp Communication Consent", name)
	for name in frappe.get_all("Cmp Authorized Pickup", filters={"family.family_name": FAMILY}, pluck="name"):
		delete("Cmp Authorized Pickup", name)
	remove_people(get_users(PARENT, LODGER, NEW_FAMILY))
	for name in frappe.get_all("Cmp Person", filters={"last_name": FAMILY}, pluck="name"):
		delete("Cmp Person", name)
