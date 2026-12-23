# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Frappe's Data Import needs of CampIT for a file of households and a file of people.

The office imports households first. A row of a person then names its household, because the office knows that
name and not the ID. The files also give a grade, which CampIT stores as a graduation year, and a second
import of one file must not add everyone again.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.permissions import add_permission
from frappe.utils import cstr, escape_html, getdate

from campit.cmp_camp.derived import ADULT, CHILD, FINAL_GRADE, KINDERGARTEN, get_school_year_end
from campit.cmp_camp.household import OTHER_ADULT


def allow_office_to_import() -> None:
	"""Let the office use Frappe's Data Import, which is for System Manager only. A Camp Manager sees their own
	imports, because a file holds every row. The rule is added beside those of other apps, and again after each
	migrate, because another app may replace the rules of Data Import with its own list.
	"""
	rule = {"parent": "Data Import", "role": "Camp Manager"}
	if frappe.db.exists("Custom DocPerm", rule):
		return

	add_permission("Data Import", "Camp Manager")
	own = {"if_owner": 1, "create": 1, "write": 1, "delete": 1}
	frappe.db.set_value("Custom DocPerm", rule, own)
	frappe.clear_cache(doctype="Data Import")


def check_imported_person(person: Document) -> None:
	"""Before an imported *person* is saved: refuse a second copy and take over the grade of the file."""
	refuse_second_copy(person)
	set_graduation_year(person)
	if role := person.get("import_household_role"):
		person.import_household_role = read_role(role)


def refuse_second_copy(person: Document) -> None:
	"""A new person with the full name and the email or birth date of another is that person. An email alone
	says little, because a family often shares one."""
	same = {field: person.get(field) for field in ("primary_email", "birth_date") if person.get(field)}
	if not person.is_new() or not same:
		return

	name = " ".join(filter(None, (person.first_name, person.last_name)))
	if frappe.get_all("Cmp Person", filters={"full_name": name}, or_filters=same, limit=1):
		frappe.throw(
			_(
				"{0} is in CampIT already, with the same email or birth date. Take this row out of the file, or change the person on their own page."
			).format(frappe.bold(escape_html(name)))
		)


def set_graduation_year(person: Document) -> None:
	"""Work out the graduation year from a grade that the file gives. A save works the grade out again."""
	before = person.get_doc_before_save()
	if not person.grade or (before and person.grade == before.grade):
		return

	year = get_school_year_end(getdate()) + FINAL_GRADE - read_grade(person.grade)
	is_year_from_file = person.graduation_year and (
		not before or person.graduation_year != before.graduation_year
	)
	if is_year_from_file and person.graduation_year != year:
		frappe.throw(
			_("The grade {0} and the Graduation Year {1} do not agree. Leave one of the two empty.").format(
				frappe.bold(escape_html(person.grade)), person.graduation_year
			)
		)
	person.graduation_year = year


def read_grade(text: str) -> int:
	"""The number of the grade that *text* names, such as "5", "Grade 5" or "Kindergarten" (0)."""
	word = cstr(text).strip().lower()
	if word in ("k", KINDERGARTEN.lower()):
		return 0

	number = word.removeprefix("grade").strip()
	if number.isdecimal() and 1 <= int(number) <= FINAL_GRADE:
		return int(number)

	frappe.throw(
		_(
			"{0} is not a grade. Write Kindergarten or a number from 1 to {1}. For someone who has finished school, give the Graduation Year."
		).format(frappe.bold(escape_html(text)), FINAL_GRADE)
	)


def read_role(text: str) -> str:
	"""The household role that *text* names. A virtual field cannot be a Select, so the file is read here."""
	word = cstr(text).strip().lower()
	for role in (ADULT, OTHER_ADULT, CHILD):
		if word == role.lower():
			return role

	frappe.throw(
		_("{0} is not a Household Role. Write Adult, Other Adult or Child.").format(
			frappe.bold(escape_html(text))
		)
	)


def refuse_second_household(household: Document) -> None:
	"""A file of people finds a household by its name, so an import makes no two with one name."""
	if household.is_new() and frappe.db.exists("Cmp Household", {"family_name": household.family_name}):
		name = frappe.bold(escape_html(household.family_name))
		frappe.throw(
			_(
				"A household called {0} is in CampIT already. If this is another family, give it its own name, such as {0} (Oak Street)."
			).format(name)
		)


def join_households(person: Document) -> None:
	"""Put *person* in the households that their row of the file names."""
	home = person.get("import_household")
	second = person.get("import_second_household")
	if home:
		join(person.name, home, person.get("import_household_role"))
	if second:
		join(person.name, second, CHILD)

	if home or second:
		# What the households just stored for this person.
		person.update(frappe.db.get_value("Cmp Person", person.name, ["family", "life_stage"], as_dict=True))


def join(person: str, family_name: str, role: str | None) -> None:
	"""Add *person* to the household called *family_name*, or give them *role* there. The right to change the
	person is the one that counts, as when their Household changes on their page."""
	household = frappe.get_doc("Cmp Household", find_household(family_name), for_update=True)
	row = next((row for row in household.members if row.member == person), None)
	row = row or household.append("members", {"member": person})
	if role and role != row.household_role:
		row.household_role = role
		# The household decides again who is a guardian.
		row.is_guardian = None
	if role == ADULT and not household.primary_contact:
		household.primary_contact = person
	household.save(ignore_permissions=True)


def find_household(family_name: str) -> str:
	found = frappe.get_all("Cmp Household", filters={"family_name": family_name}, pluck="name", limit=2)
	name = frappe.bold(escape_html(family_name))
	if not found:
		frappe.throw(
			_("There is no household called {0}. Import the households first, or check the spelling.").format(
				name
			)
		)
	if len(found) > 1:
		frappe.throw(
			_(
				"More than one household is called {0}. Give each its own name, such as {0} (Oak Street)."
			).format(name)
		)
	return found[0]
