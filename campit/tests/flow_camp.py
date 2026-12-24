# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp weeks and the families of flow_tests/test_register.py and test_home.py, made with bench execute.

The flow user Camp Family is Ruth, with Anna and Ethan as her children and the flow user Camp Counselor as an
Other Adult in the house. The flow user Camp User is nobody yet: that family types in who it is.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.household import OTHER_ADULT
from campit.tests.flow_users import check_site, get_email
from campit.tests.people import make_household, make_person

FAMILY = "Flowfamily"
FORM = "Flow Questions"
WEEK = "Flow Camp"
# Anna has the one place of this camp week, and Clara of another family waits for it.
FULL_WEEK = f"{WEEK} Mini"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {title: name} of the camp weeks."""
	check_site()
	remove()
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	form = make_form()
	weeks = [make_week(f"{WEEK} {number}", 20 + 10 * number, question_set=form) for number in (1, 2)]
	full_week = make_week(FULL_WEEK, 60, capacity=1)

	parent = get_email("Camp Family")
	ruth = make_person("Ruth", 40, last_name=FAMILY, user=parent, primary_email=parent)
	paul = make_person("Paul", 25, last_name=FAMILY, user=get_email("Camp Counselor"))
	anna = make_person("Anna", 10, last_name=FAMILY, gender="Female")
	ethan = make_person("Ethan", 8, last_name=FAMILY, gender="Male")
	roles = {ruth.name: ADULT, paul.name: OTHER_ADULT, anna.name: CHILD, ethan.name: CHILD}
	make_household(FAMILY, roles)
	clara = make_person("Clara", 9, last_name=FAMILY, gender="Female")
	make_household(f"{FAMILY} Next Door", {clara.name: CHILD})
	for child in (anna, clara):
		make_registration(full_week, child)
	return {week.title: week.name for week in (*weeks, full_week)}


def make_form() -> str:
	question = {
		"label": "Shirt size",
		"question_type": "Select",
		"options": "Youth Small\nYouth Medium",
		"is_required": 1,
	}
	form = {"doctype": "Cmp Question Set", "title": FORM, "questions": [question]}
	return frappe.get_doc(form).insert().name


def make_week(title: str, days: int, **values) -> Document:
	"""A camp week for children that starts in *days* days."""
	start = add_days(nowdate(), days)
	week = {
		"doctype": "Cmp Session",
		"title": title,
		"session_type": "Resident Week",
		"start_date": start,
		"end_date": add_days(start, 5),
		"min_age": 7,
		"max_age": 12,
		"capacity": 20,
		"publish": 1,
		"selections": [{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}],
		"items": [{"item": "Before Care"}, {"item": "Boat Trip", "is_limited": 1, "quantity_needed": 1}],
		**values,
	}
	return frappe.get_doc(week).insert()


def remove() -> None:
	"""Remove it, with what the families did."""
	check_site()
	filters = {
		"Cmp Registration": {"event.title": ("like", f"{WEEK}%")},
		"Cmp Household": {"family_name": ("like", f"{FAMILY}%")},
		"Cmp Person": {"last_name": FAMILY},
		"Cmp Session": {"title": ("like", f"{WEEK}%")},
		"Cmp Question Set": {"title": FORM},
	}
	for doctype, about in filters.items():
		for name in frappe.get_all(doctype, filters=about, pluck="name"):
			frappe.delete_doc(doctype, name, force=True, delete_permanently=True)
