# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The household of flow_tests/test_family.py, made with bench execute.

The flow user Camp Family is Grace, the guardian of Noah, and the flow user Camp Counselor is Peter, an Other
Adult in the house. The flow user Camp User is nobody yet.
"""

import frappe

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import OTHER_ADULT
from campit.tests.flow_users import check_site, get_email
from campit.tests.people import make_household, make_person

FAMILY = "Flowhouse"


def make() -> None:
	"""Make the household anew."""
	check_site()
	remove()
	parent = get_email("Camp Family")
	grace = make_person(
		"Grace", 40, last_name=FAMILY, user=parent, primary_email=parent, primary_phone="+1 555 010 0110"
	)
	peter = make_person("Peter", 25, last_name=FAMILY, user=get_email("Camp Counselor"))
	noah = make_person("Noah", 10, last_name=FAMILY, gender="Male")
	make_household(FAMILY, {grace.name: ADULT, peter.name: OTHER_ADULT, noah.name: CHILD})


def remove() -> None:
	"""Remove it, with whom and what the tests added."""
	check_site()
	filters = {
		"Cmp Communication Consent": {"person.last_name": FAMILY},
		"Cmp Household": {"family_name": ("like", f"{FAMILY}%")},
		"Cmp Person": {"last_name": FAMILY},
	}
	for doctype, about in filters.items():
		for name in frappe.get_all(doctype, filters=about, pluck="name"):
			frappe.delete_doc(doctype, name, force=True, delete_permanently=True)
