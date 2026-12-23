# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Family screen of the web app: a user's household, the people in it, and who may change what.

An adult changes themselves. A guardian also changes the children and the address, and adds people. The browser
never names a household: the server takes the one that the signed-in user is in. A field that the browser
leaves out keeps its value, so two parents who save at once don't undo each other.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from campit.accounts import get_tidy_email, get_tidy_name, open_household
from campit.cmp_camp.derived import ADULT, CHILD, get_age, get_life_stage
from campit.cmp_camp.household import get_own_person
from campit.photos import get_photo_address

# What the browser gets about someone whom the user may change.
PERSON_FIELDS = (
	"name",
	"first_name",
	"last_name",
	"nickname",
	"full_name",
	"birth_date",
	"age",
	"gender",
	"graduation_year",
	"grade",
	"photo",
)


@frappe.whitelist(methods=["POST"])
def add_person(
	first_name: str,
	last_name: str,
	birth_date: str | None = None,
	gender: str | None = None,
	graduation_year: int | None = None,
	household_role: str = CHILD,
	nickname: str | None = None,
	primary_email: str | None = None,
	primary_phone: str | None = None,
) -> dict:
	"""Add someone to the household of the signed-in guardian, and return them as get_people does.

	A second tap, or a second try after a lost connection, returns the same person.
	"""
	household = get_household_to_change()
	values = get_tidy_values(
		{
			"first_name": first_name,
			"last_name": last_name,
			"nickname": nickname,
			"birth_date": birth_date,
			"gender": gender or "Unverified",
			"graduation_year": graduation_year,
			"primary_email": primary_email,
			"primary_phone": primary_phone,
		}
	)
	person = frappe.get_doc({"doctype": "Cmp Person", **values})
	check_person(person, household_role)
	if found := find_in_household(household, person):
		return get_people([found])[0]

	person.insert(ignore_permissions=True)
	row = {"member": person.name, "household_role": household_role}
	household.append("members", {**row, "is_guardian": int(household_role == ADULT)})
	household.save(ignore_permissions=True)
	return get_people([person.name])[0]


def get_household_to_change() -> Document:
	"""The household of the signed-in guardian, locked. An adult who is in none gets one of their own."""
	own = get_own_person()
	# The second read is under a lock, so that two taps at once make one household.
	family = frappe.db.get_value("Cmp Person", own, "family") or frappe.db.get_value(
		"Cmp Person", own, "family", for_update=True
	)
	if family:
		household = frappe.get_doc("Cmp Household", family, for_update=True)
		if any(row.member == own and row.is_guardian for row in household.members):
			return household
	else:
		person = frappe.get_doc("Cmp Person", own)
		if person.life_stage != CHILD:
			return open_household(person)
	frappe.throw(
		_("Only a guardian of the household can change this. If you should be one, please call the camp."),
		frappe.PermissionError,
	)


def get_tidy_values(given: dict) -> dict:
	"""The details in *given* as CampIT keeps them, without those that the browser did not send (None)."""
	values = {field: value for field, value in given.items() if value is not None}
	for field, value in values.items():
		if isinstance(value, str):
			value = value.strip()
		if field in ("first_name", "last_name", "nickname") and value:
			value = get_tidy_name(value)
		elif field == "primary_email" and value:
			value = get_tidy_email(value)
		elif field == "birth_date":
			value = getdate(value) if value else None
		values[field] = value
	return values


def check_person(person: Document, role: str | None) -> None:
	"""Refuse a *person* who lacks what the camp needs, or whose age does not fit the household *role*."""
	if not person.first_name:
		frappe.throw(_("Enter the first name."))
	if role == CHILD and not person.birth_date:
		frappe.throw(_("Enter the birth date of {0}.").format(person.first_name))
	if role == CHILD and person.gender not in ("Female", "Male"):
		frappe.throw(_("Choose the gender of {0}.").format(person.first_name))

	stage = get_life_stage(None, get_age(person.birth_date))
	if role == CHILD and stage == ADULT:
		frappe.throw(_("{0} is an adult by this birth date. Add them as an adult.").format(person.first_name))
	if role != CHILD and stage == CHILD:
		frappe.throw(_("{0} is a child by this birth date.").format(person.first_name))


def find_in_household(household: Document, person: Document) -> str | None:
	"""The one in *household* whom the unsaved *person* describes too, or a refusal when the details differ."""
	fields = ("nickname", "birth_date", "gender", "graduation_year", "primary_email", "primary_phone")
	full_name = " ".join(filter(None, (person.first_name, person.last_name)))
	# Under a lock, which also finds whom a first tap added a moment ago.
	found = frappe.db.get_value(
		"Cmp Person",
		{
			"name": ("in", [row.member for row in household.members]),
			"full_name": full_name,
			"birth_date": person.birth_date or ("is", "not set"),
		},
		["name", *fields],
		as_dict=True,
		for_update=True,
	)
	if not found:
		return None
	if any((found[field] or None) != (person.get(field) or None) for field in fields):
		frappe.throw(_("{0} is in your household already.").format(full_name))
	return found.name


def get_people(people: list[str]) -> list[dict]:
	"""The details of *people* in that order. The caller checks who may read them."""
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", people)}, fields=PERSON_FIELDS)
	for row in rows:
		row.photo = get_photo_address(row.name, row.photo)
		# An unknown age is stored as 0.
		row.age = row.age if row.birth_date else None
	return sorted(rows, key=lambda row: people.index(row.name))
