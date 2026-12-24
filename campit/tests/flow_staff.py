# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The forms, the camp week and the staff check of flow_tests/test_staff.py, made with bench execute.

The flow user New Family is Micah, who applies to serve. The camp does not know his birth date.
"""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.staff import add_staff
from campit.cmp_staff.clearance import get_required_types
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.tests import flow_season
from campit.tests.flow_camp import WEEK, delete_where, make_week
from campit.tests.flow_forms import TEXT, add_form
from campit.tests.flow_users import NEW_FAMILY, check_site, get_user, get_users, remove_people
from campit.tests.people import make_person
from campit.tests.test_sample_data import make_email_account

FAMILY = "Flowstaff"
STAFF_WEEK = f"{WEEK} Staff"
LATER_WEEK = f"{WEEK} of a Later Season"
APPLICATION, REFERENCE, AGREEMENT = "Flow Application", "Flow Reference", "Flow Agreement"
CHECK_TYPE = "Flow Check"
POSITION = "Counselor"
RESPONSE = "Cmp Form Response"


def make() -> None:
	"""Make all of it anew."""
	remove()
	make_email_account()
	frappe.db.set_single_value("Cmp Settings", "enable_staff_hiring", 1)
	questions = [{"label": "What did you do at a camp?", "question_type": "Small Text", "is_required": 1}]
	about = [
		{"label": "How long have you known them?", "question_type": "Data", "is_required": 1},
		{
			"label": "Would you let them look after your child?",
			"question_type": "Select",
			"options": "Yes\nNo",
			"is_required": 1,
		},
	]
	for title, values in (
		(APPLICATION, {"kind": "Application", "questions": questions, "references_needed": 1}),
		(REFERENCE, {"kind": "Reference", "questions": about}),
	):
		# Before the forms of the site, because the oldest one counts.
		form = add_form(title, **values)
		frappe.db.set_value("Cmp Question Set", form, "creation", "2000-01-01", update_modified=False)
	add_form(AGREEMENT, kind="Waiver", body=TEXT, needed_for="Every Staff Member", valid_for="Once")
	frappe.get_doc({"doctype": "Cmp Background Check Type", "type": CHECK_TYPE}).insert()
	make_week(STAFF_WEEK, 30, health_form_needed="Not Needed")
	login = get_user(NEW_FAMILY)
	make_person("Micah", last_name=FAMILY, user=login.name, primary_email=login.email)
	frappe.db.commit()
	flow_season.take_jobs()


def hire() -> None:
	"""The office moves the card to Hired, and places Micah in the camp week."""
	person = get_micah()
	application = frappe.get_doc(RESPONSE, {"person": person, "kind": "Application"})
	application.stage = "Hired"
	application.save()
	place(frappe.db.get_value("Cmp Session", {"title": STAFF_WEEK}))


def place(week: str) -> None:
	add_staff(get_micah(), [week], POSITION, frappe.generate_hash(length=32), confirmed=[])


def place_in_a_later_season() -> None:
	"""Nobody can fill in the health form for it yet."""
	place(make_week(LATER_WEEK, 900, health_form_needed="Every Camper").name)


def record_checks(status: str) -> None:
	"""The office types in the result of each check that the position needs. A Cleared covers a later season too."""
	last_day = add_days(nowdate(), 1000) if status == "Cleared" else None
	for check_type in get_required_types(POSITION):
		make_check(get_micah(), check_type.name, status, expires_on=last_day)


def read_reference() -> dict[str, str]:
	"""{question: answer} of the referee."""
	reference = frappe.get_doc(RESPONSE, {"question_set.title": REFERENCE})
	return {row.label: row.answer for row in reference.answers}


def get_micah() -> str:
	return frappe.db.get_value("Cmp Person", {"last_name": FAMILY})


def remove() -> None:
	check_site()
	delete_where("Cmp Background Check", {"person.last_name": FAMILY})
	delete_where(RESPONSE, {"person.last_name": FAMILY})
	delete_where("Cmp Registration", {"attendee.last_name": FAMILY})
	remove_people(get_users(NEW_FAMILY))
	delete_where("Cmp Person", {"last_name": FAMILY})
	delete_where("Cmp Session", {"title": ("in", (STAFF_WEEK, LATER_WEEK))})
	delete_where("Cmp Question Set", {"title": ("in", (APPLICATION, REFERENCE, AGREEMENT))})
	delete_where("Cmp Background Check Type", {"name": CHECK_TYPE})
	frappe.db.set_single_value("Cmp Settings", "enable_staff_hiring", 0)
	flow_season.remove_emails()
	# Each test answers from the same place.
	frappe.cache.delete_keys("rl:campit.")
