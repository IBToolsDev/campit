# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The family of flow_tests/test_ready_for_camp.py, which gets three children ready, made with bench execute.

The flow user Camp Family is Naomi. Her children are Grace, who is 18 and the flow user New Family, Ben and Lily. Ben
also lives with Daniel, his other guardian. There is Paul too, the flow user Camp Counselor, who must not collect Ben.
"""

import frappe

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.forms_reminder import send_forms_reminder
from campit.cmp_camp.numbers import get_missing_card
from campit.cmp_camp.report.camp_forms_status.camp_forms_status import execute as get_forms_status
from campit.cmp_camp.report.camp_missing_items.camp_missing_items import execute as get_missing_items
from campit.setup.sample_data import delete_documents
from campit.tests import flow_season
from campit.tests.flow_camp import WEEK, delete_where, make_week
from campit.tests.flow_forms import TEXT, add_form
from campit.tests.flow_household import LODGER, PARENT
from campit.tests.flow_users import (
	NEW_FAMILY,
	add_person,
	check_site,
	get_email,
	get_user,
	get_users,
	remove_people,
)
from campit.tests.people import make_household, make_person
from campit.tests.test_sample_data import make_email_account

FAMILY = "Flowready"
DAY_WEEK = f"{WEEK} by Day"
WAIVER, CONSENT, SHIRT = "Flow Release", "Flow Consent", "Flow Shirt"
CHILDREN = ("Grace", "Ben", "Lily")
OWN = {"person.last_name": FAMILY}
REMINDERS = {"send_key": ("like", "forms-%")}
OFFICE = "Camp Office"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {first name: registration} of the children."""
	remove_all()
	# Publishing asks for it, and so does the reminder.
	make_email_account()
	add_form(WAIVER, kind="Waiver", body=TEXT)
	add_form(CONSENT, kind="Waiver", body=TEXT, with_health_form=1)
	add_form(SHIRT, kind="Form", questions=[{"label": "Shirt size", "is_required": 1}])
	week = make_week(
		DAY_WEEK, 20, session_type="Day Camp Week", max_age=18, health_form_needed="Every Camper"
	)

	naomi, paul = (add_adult(name, login) for name, login in (("Naomi", PARENT), ("Paul", LODGER)))
	daniel = make_person("Daniel", 41, last_name=FAMILY, primary_email=get_email("Daniel")).name
	login = get_user(NEW_FAMILY)
	grace = make_person(
		"Grace", 18, last_name=FAMILY, gender="Female", user=login.name, primary_email=login.email
	)
	ben = make_person("Ben", 10, last_name=FAMILY, gender="Male")
	lily = make_person("Lily", 8, last_name=FAMILY, gender="Female")
	children = {child.name: CHILD for child in (grace, ben, lily)}
	home = make_household(FAMILY, {naomi: ADULT, **children}, primary_contact=naomi)
	make_household(f"{FAMILY} Two", {daniel: ADULT, paul: ADULT, ben.name: CHILD})
	frappe.get_doc(
		{"doctype": "Cmp Pickup Restriction", "child": ben.name, "restricted_person": paul}
	).insert()
	names = {
		child.first_name: make_registration(week, child, household=home.name).name
		for child in (grace, ben, lily)
	}
	frappe.db.commit()
	flow_season.take_jobs()
	return names


def add_adult(first_name: str, login: str) -> str:
	user = get_user(login)
	return make_person(first_name, 40, last_name=FAMILY, user=user.name, primary_email=user.email).name


def remind() -> dict[str, list[dict[str, str]]]:
	"""Do what the scheduler does on a Monday, as if none had been sent before. Returns {address: its emails}."""
	delete_documents("Cmp Message", REMINDERS)
	send_forms_reminder()
	frappe.db.commit()
	return flow_season.get_emails()


def read_office() -> dict:
	"""What the numbers of the office say about this family: how many are not done, {first name: {item: state}} of what
	is missing, and {item: [how many need it, how many have done it]}.
	"""
	frappe.set_user(get_user(OFFICE).name)
	missing = {name: {} for name in CHILDREN}
	for row in get_missing_items()[1]:
		missing[frappe.db.get_value("Cmp Person", row["attendee"], "first_name")][row["item"]] = row["state"]
	forms = {row["item"]: [row["needed"], row["done"]] for row in get_forms_status()[1]}
	return {"not_done": get_missing_card()["value"], "missing": missing, "forms": forms}


def get_profile(person: str) -> dict[str, str]:
	"""{name, review} of the health form of the child with this first name."""
	filters = {"person.last_name": FAMILY, "person.first_name": person}
	name, status = frappe.db.get_value("Cmp Health Profile", filters, ["name", "review_status"])
	return {"name": name, "review": status}


def remove() -> None:
	"""Remove it, and make its users the people again whom the other flow tests know."""
	remove_all()
	for name in (PARENT, LODGER):
		add_person(name, get_user(name))


def remove_all() -> None:
	check_site()
	delete_where("Cmp Pickup Restriction", {"child.last_name": FAMILY})
	delete_where("Cmp Form Response", {"subject.last_name": FAMILY})
	delete_where("Cmp Health Profile", OWN)
	delete_where("Cmp Registration", {"attendee.last_name": FAMILY})
	delete_documents("Cmp Message", REMINDERS)
	remove_people(get_users(PARENT, LODGER, NEW_FAMILY))
	delete_where("Cmp Household", {"family_name": ("like", f"{FAMILY}%")})
	delete_where("Cmp Person", {"last_name": FAMILY})
	delete_where("Cmp Session", {"title": DAY_WEEK})
	delete_where("Cmp Question Set", {"title": ("in", (WAIVER, CONSENT, SHIRT))})
	flow_season.remove_emails()
