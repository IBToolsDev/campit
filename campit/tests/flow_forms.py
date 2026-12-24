# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp week, the forms and the family of flow_tests/test_forms.py and test_health_form.py, made with bench
execute.

The flow user Camp Family is Naomi, and New Family is Daniel. They are the guardians of Anna, Ethan and Ella, who all
go to the same camp week.
"""

from io import BytesIO

import frappe
from PIL import Image

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.required_forms import get_responses, mark_for_correction
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import DOCUMENTS, FAMILY_FIELDS
from campit.cmp_health.doctype.cmp_medication.cmp_medication import get_medications
from campit.tests.flow_camp import delete_where, make_week
from campit.tests.flow_household import PARENT
from campit.tests.flow_users import NEW_FAMILY, add_person, check_site, get_user, get_users, remove_people
from campit.tests.people import make_household, make_person

FAMILY = "Flowforms"
WEEK = "Flow Forms Week"
WAIVER, SWIMMING, CONSENT = "Flow Release", "Flow Swimming", "Flow Consent"
CHILDREN = ("Anna", "Ethan", "Ella")
TEXT = (
	"<p>The camper may take part in all activities.</p><ol><li data-list='bullet'>Camp has risks.</li></ol>"
)
OWN = {"person.last_name": FAMILY}


def make(health: bool = False) -> dict[str, str]:
	"""Make all of it anew: a waiver and a form with questions, or with *health* the health form and its consent.

	Returns {first name: person}, and the forms by their titles.
	"""
	remove_all()
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	parents = {}
	for first_name, user in (("Naomi", get_user(PARENT)), ("Daniel", get_user(NEW_FAMILY))):
		person = make_person(first_name, 40, last_name=FAMILY, user=user.name, primary_email=user.email)
		parents[person.name] = ADULT
	children = [
		make_person(name, 10 - number, last_name=FAMILY, gender="Male" if name == "Ethan" else "Female")
		for number, name in enumerate(CHILDREN)
	]
	make_household(FAMILY, {**parents, **{child.name: CHILD for child in children}})
	forms = make_health_forms() if health else make_forms()
	week = make_week(WEEK, 30, health_form_needed="Every Camper" if health else "Not Needed")
	for child in children:
		make_registration(week, child)
	return {**{child.first_name: child.name for child in children}, **forms}


def make_forms() -> dict[str, str]:
	questions = [
		{
			"label": "Can swim",
			"question_type": "Select",
			"options": "Not yet\nYes",
			"is_required": 1,
		},
		{"label": "Swim card", "question_type": "Attach", "is_required": 1},
		{"label": "Phone of the swim teacher", "question_type": "Phone"},
	]
	return {
		WAIVER: add_form(WAIVER, kind="Waiver", body=TEXT),
		SWIMMING: add_form(SWIMMING, kind="Form", questions=questions),
	}


def make_health_forms() -> dict[str, str]:
	order = {"doctype": "Cmp Standing Order", "medication_name": "Flow Ibuprofen"}
	frappe.get_doc(order).insert()
	return {CONSENT: add_form(CONSENT, kind="Waiver", body=TEXT, with_health_form=1)}


def add_form(title: str, **values) -> str:
	form = {"doctype": "Cmp Question Set", "title": title, "needed_for": "Every Camper", **values}
	return frappe.get_doc(form).insert().name


def send_back(form: str, person: str, note: str) -> None:
	"""Ask for a correction of the last answer to *form* about *person*, as the office does."""
	mark_for_correction(get_responses([person])[form, person][0].name, note)


def read_responses(form: str) -> dict[str, list]:
	"""{first name: [the typed name, the pixels of its photo]} of each response to *form*, the newest first."""
	found = {}
	for name in frappe.get_all(
		"Cmp Form Response", {"question_set": form}, pluck="name", order_by="creation desc"
	):
		response = frappe.get_doc("Cmp Form Response", name)
		photos = [row.answer for row in response.answers if (row.answer or "").startswith("/private/files/")]
		child = frappe.db.get_value("Cmp Person", response.subject, "first_name")
		found.setdefault(child, []).append([response.signer_name, *(get_size(photo) for photo in photos)])
	return found


def get_size(file_url: str) -> list[int]:
	content = frappe.get_doc("File", {"file_url": file_url}).get_content()
	return list(Image.open(BytesIO(content)).size)


def read_health(person: str) -> dict:
	"""What the family told the nurse about *person*."""
	profile = frappe.get_doc("Cmp Health Profile", {"person": person})
	return {
		**{field: profile.get(field) for field in FAMILY_FIELDS if profile.get(field)},
		**{field: get_size(profile.get(field)) for field in DOCUMENTS if profile.get(field)},
		"medicines": [row.medication_name for row in get_medications(person, ["medication_name"])],
		"is_finished": bool(profile.confirmed_by_family_on),
	}


def review(person: str) -> None:
	"""Save the health form of *person* as the nurse does who reads it. Nothing changes that a family sees."""
	frappe.get_doc("Cmp Health Profile", {"person": person}).save()


def correct_dose(person: str, dose: str) -> None:
	"""Change the only medicine of *person* as the nurse does."""
	frappe.get_doc("Cmp Medication", {"person": person}).update({"dose": dose}).save()


def restrict(person: str) -> None:
	"""Keep the user Camp Family from the child *person*."""
	naomi = frappe.db.get_value("Cmp Person", {"user": get_user(PARENT).name}, "name")
	restriction = {"doctype": "Cmp Pickup Restriction", "child": person, "restricted_person": naomi}
	frappe.get_doc(restriction).insert()


def remove() -> None:
	"""Remove it, and make Camp Family the person again whom the other flow tests know."""
	remove_all()
	add_person(PARENT, get_user(PARENT))


def remove_all() -> None:
	check_site()
	delete_where("Cmp Pickup Restriction", {"child.last_name": FAMILY})
	delete_where("Cmp Form Response", {"subject.last_name": FAMILY})
	delete_where("Cmp Medication", OWN)
	delete_where("Cmp Health Profile", OWN)
	delete_where("Cmp Standing Order", {"medication_name": ("like", "Flow %")})
	delete_where("Cmp Registration", {"attendee.last_name": FAMILY})
	remove_people(get_users(PARENT, NEW_FAMILY))
	delete_where("Cmp Household", {"family_name": FAMILY})
	delete_where("Cmp Person", {"last_name": FAMILY})
	delete_where("Cmp Session", {"title": WEEK})
	delete_where("Cmp Question Set", {"title": ("in", (WAIVER, SWIMMING, CONSENT))})
