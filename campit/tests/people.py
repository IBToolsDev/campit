# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Made-up people, households and users for the tests."""

from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.utils import add_years, nowdate

from campit.accounts import get_address
from campit.roles import grant_camp_access


def make_user(profile: str) -> str:
	"""A new user with the role profile *profile*, such as Camp Family."""
	email = f"{frappe.generate_hash(length=10)}@example.com"
	user = {"doctype": "User", "email": email, "first_name": "Ruth", "send_welcome_email": 0}
	name = frappe.get_doc(user).insert(ignore_permissions=True).name
	grant_camp_access(name, profile)
	return name


def make_person(first_name: str, age: int | None = None, **values) -> Document:
	"""A new person, of *age* years today when it is given."""
	if age is not None:
		values["birth_date"] = add_years(nowdate(), -age)
	person = {"doctype": "Cmp Person", "first_name": first_name, "last_name": "Testfamily", **values}
	return frappe.get_doc(person).insert()


def forget_people():
	"""Before a test about a pickup restriction, which means people by their name and birth date: the tests before it
	made people with the same ones.
	"""
	frappe.db.delete("Cmp Pickup Restriction")
	everyone = {"birth_date": ("is", "set")}
	frappe.db.set_value("Cmp Person", everyone, "birth_date", None, update_modified=False)


def make_household(family_name: str, roles: dict[str, str | None], **values) -> Document:
	"""A new household from *roles*, {person: household role}. A role of None is left for Campit to fill in."""
	rows = [{"member": person, "household_role": role} for person, role in roles.items()]
	household = {"doctype": "Cmp Household", "family_name": family_name, "members": rows, **values}
	return frappe.get_doc(household).insert()


def forget_user(user: str):
	"""What Frappe does after *user* asked it to delete their data."""
	request = frappe.get_doc({"doctype": "Personal Data Deletion Request", "email": get_address(user)})
	with patch.object(type(request), "send_verification_mail"):
		request.insert()
	request._anonymize_data()


def fill_system_settings():
	"""Set what a new site must have before a test can save its System Settings."""
	for field, value in {"language": "en", "time_zone": "America/New_York"}.items():
		if not frappe.db.get_single_value("System Settings", field):
			frappe.db.set_single_value("System Settings", field, value)
