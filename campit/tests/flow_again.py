# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family that comes back in a new season, for flow_tests/test_register_again.py, made with bench execute.

The flow user Camp Family is Ruth of flow_camp.py. A year ago she registered Anna and Ethan for the camp week of which
Flow Camp 1 is the copy, Anna with a church group, and did all their forms. Anna takes two medicines.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, now_datetime

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_pickup import restrict
from campit.form_page import submit_form
from campit.health_form import confirm_health_form, get_health_form, save_health_form, save_medication
from campit.orders import place_order
from campit.payment_mode import FREE
from campit.tests import flow_forms, flow_money
from campit.tests.clock import at
from campit.tests.flow_camp import FAMILY, WEEK, delete_where, make_form, make_week
from campit.tests.flow_forms import CONSENT, SWIMMING, TEXT, WAIVER, add_form
from campit.tests.flow_groups import CHURCH
from campit.tests.flow_household import PARENT
from campit.tests.flow_users import get_user, get_users, remove_people
from campit.tests.money import change_settings
from campit.tests.people import make_household, make_person
from campit.tests.test_health_form import HEALTHY
from campit.tests.test_orders import make_key

LAST_WEEK, COMING_WEEK = f"{WEEK} Before", flow_money.FAMILY_WEEK
SIZES = {"Anna": "Youth Medium", "Ethan": "Youth Small"}
MEDICINES = ("Flow Inhaler", "Flow Cetirizine")
NAME, ADDRESS = f"Ruth {FAMILY}", "12 Lake Road"


def make(mode: str = FREE) -> dict[str, str]:
	"""Make all of it anew, for a camp where families pay by *mode*. Returns {first name: person} of the children."""
	children, week = make_last_season(LAST_WEEK)
	values = {"question_set": week.question_set, "health_form_needed": week.health_form_needed}
	make_week(COMING_WEEK, 30, copied_from=week.name, **values)
	make_week(f"{WEEK} 2", 40, session_type="Day Camp Week")
	if mode != FREE:
		change_settings(payment_mode=mode, payment_gateway=None)
		flow_money.set_price(COMING_WEEK, 300)
	return children


def make_last_season(title: str, mode: str = FREE, price: float = 0) -> tuple[dict[str, str], Document]:
	"""The camp week *title* of last season, which costs *price*, and the children who were there: {first name: person}."""
	remove()
	remove_people(get_users(PARENT))
	change_settings(payment_mode=mode, payment_gateway=None)
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	parent = get_user(PARENT)
	with at(add_days(now_datetime(), -366)):
		children = make_family(parent)
		week = make_week(title, 30, question_set=make_form(), health_form_needed="Every Camper")
		if price:
			flow_money.set_price(title, price)
		group = make_group(week, 5, organization=make_organization(CHURCH).name)
		forms = make_forms()
		frappe.set_user(parent.name)
		for name, person in children.items():
			go(name, person, week.name, group.join_code if name == "Anna" else None, forms, price)
		frappe.set_user("Administrator")
	return children, week


def make_family(parent) -> dict[str, str]:
	ruth = make_person("Ruth", 40, last_name=FAMILY, user=parent.name, primary_email=parent.email)
	children = {
		name: make_person(name, age, last_name=FAMILY, gender=gender).name
		for name, age, gender in (("Anna", 10, "Female"), ("Ethan", 8, "Male"))
	}
	make_household(FAMILY, {ruth.name: ADULT, **{person: CHILD for person in children.values()}})
	return children


def make_forms() -> dict[str, str]:
	questions = [
		{"label": "Can swim", "question_type": "Select", "options": "Not yet\nYes", "is_required": 1},
		{"label": "Afraid of"},
	]
	return {
		WAIVER: add_form(WAIVER, kind="Waiver", body=TEXT),
		SWIMMING: add_form(SWIMMING, kind="Form", questions=questions),
		CONSENT: add_form(CONSENT, kind="Waiver", body=TEXT, with_health_form=1),
	}


def go(name: str, person: str, week: str, join_code: str | None, forms: dict[str, str], price: float) -> None:
	"""Ruth registers the child *name* for *week*, and does what the camp asks for."""
	line = {
		"attendee": person,
		"session": week,
		"selection": "Camper",
		"answers": {"shirt_size": SIZES[name]},
	}
	cart = {"lines": [line], "join_code": join_code, **({"due_shown": price} if price else {})}
	order = place_order(cart, make_key())
	registrations = [order["registrations"][0]["name"]]
	signature = {"version": 1, "signer_name": NAME, "agreed": True}
	submit_form(forms[WAIVER], registrations, {}, make_key(), **signature)
	submit_form(forms[SWIMMING], registrations, {"can_swim": "Yes", "afraid_of": "The dark"}, make_key())

	save_health_form(person, HEALTHY, get_health_form(person)["modified"])
	if name == "Anna":
		for medicine in MEDICINES:
			values = {"medication_name": medicine, "dose": "1", "at_breakfast": 1}
			save_medication(person, None, values, get_health_form(person)["modified"])
	consent = {"form": forms[CONSENT], "registration": registrations[0], "answers": {}, **signature}
	confirm_health_form(person, make_key(), [consent], get_health_form(person)["modified"])


def come_back() -> None:
	"""The office registers Anna and Ethan for the camp week that comes."""
	week = frappe.get_doc("Cmp Session", {"title": COMING_WEEK})
	for name in SIZES:
		child = frappe.get_doc("Cmp Person", {"first_name": name, "last_name": FAMILY})
		answers = [{"question": "shirt_size", "answer": SIZES[name]}]
		make_registration(week, child, answers=answers, by_code=False)


def keep_ruth_away() -> None:
	"""Ruth may not collect Anna any more, so the camp hides the address of the household from her."""
	household = frappe.get_doc("Cmp Household", {"family_name": FAMILY})
	household.update({"address_line1": ADDRESS}).save()
	names = ("Ruth", "Anna")
	ruth, anna = (
		frappe.db.get_value("Cmp Person", {"first_name": name, "last_name": FAMILY}) for name in names
	)
	restrict(anna, ruth)


def change_sizes() -> None:
	"""The shirt that Ethan had last time is no longer made."""
	form = frappe.get_doc("Cmp Question Set", {"title": "Flow Questions"})
	form.questions[0].options = "Youth Medium\nYouth Large"
	form.save()


def read_responses(title: str) -> dict[str, list]:
	"""What `flow_forms.read_responses` gives for the form *title*."""
	return flow_forms.read_responses(frappe.db.get_value("Cmp Question Set", {"title": title}))


def read_medicines(person: str) -> dict[str, list[str]]:
	return {"names": frappe.get_all("Cmp Medication", {"person": person}, pluck="medication_name")}


def remove() -> None:
	"""Remove it, and make camp free again."""
	own = {"person.last_name": FAMILY}
	delete_where("Cmp Pickup Restriction", {"child.last_name": FAMILY})
	delete_where("Cmp Form Response", {"subject.last_name": FAMILY})
	delete_where("Cmp Medication", own)
	delete_where("Cmp Health Profile", own)
	flow_money.remove()
	delete_where("Cmp Question Set", {"title": ("in", (WAIVER, SWIMMING, CONSENT))})
