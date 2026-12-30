# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The users that the flow tests (flow_tests/) sign in as: one for each Camp role and each role profile, and a
family that the camp does not know yet. Each other user of the web app has a person and a household.

The flow tests run outside the site, so they call this module with bench execute. It works only on a site
that allows tests.
"""

import frappe
from frappe.model.document import Document
from frappe.utils.password import get_encryption_key

from campit.cmp_camp.derived import ADULT
from campit.roles import APP_ROLES, DESK_ROLES

NEW_FAMILY = "New Family"


def make(password: str) -> None:
	"""Make the users anew, all with *password*."""
	check_site()
	remove()
	# A new site makes the key that signs links on first use, and the web server reads it up to a minute later.
	get_encryption_key()

	accounts = {role: {"roles": [{"role": role}]} for role in (*DESK_ROLES, *APP_ROLES)}
	for profile in frappe.get_all("Role Profile", filters={"name": ("like", "Camp %")}, pluck="name"):
		accounts[profile] = {"role_profiles": [{"role_profile": profile}]}
	accounts[NEW_FAMILY] = {"role_profiles": [{"role_profile": "Camp Family"}]}

	# Frappe refuses more than 60 new users in an hour, which a few runs of the tests would pass.
	frappe.local.conf.throttle_user_limit = 10_000
	for name, access in accounts.items():
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": get_email(name),
				"first_name": name,
				"new_password": password,
				"send_welcome_email": 0,
				**access,
			}
		).insert()
		if name != NEW_FAMILY and not set(DESK_ROLES) & set(frappe.get_roles(user.name)):
			add_person(name, user)


def get_user(name: str) -> Document:
	return frappe.get_doc("User", {"email": get_email(name)})


def add_person(name: str, user: Document) -> None:
	"""The person and the household of *user*, so that the web app opens its tabs and not About you."""
	person = frappe.get_doc(
		{"doctype": "Cmp Person", "first_name": name, "primary_email": user.email, "user": user.name}
	).insert()
	frappe.get_doc(
		{
			"doctype": "Cmp Household",
			"family_name": name,
			"primary_contact": person.name,
			"members": [{"member": person.name, "household_role": ADULT, "is_guardian": 1}],
		}
	).insert()


def remove() -> None:
	"""Remove the users, their people and households, and the contacts that Frappe made for them."""
	check_site()
	users = get_users()
	remove_people(users)
	for name in frappe.get_all("Contact", filters={"user": ("in", users or ["none"])}, pluck="name"):
		delete("Contact", name)
	for name in users:
		delete("User", name)


def get_users(*names: str) -> list[str]:
	"""The users that `make` made: all, or those with *names*."""
	emails = ("in", [get_email(name) for name in names]) if names else ("like", get_email("%"))
	return frappe.get_all("User", filters={"email": emails}, pluck="name")


def remove_people(users: list[str]) -> None:
	"""Remove the people who sign in as *users*, and their households."""
	if not users:
		# An empty "in" filter matches the records that have no user.
		return
	people = frappe.get_all("Cmp Person", filters={"user": ("in", users)}, pluck="name")
	households = frappe.get_all("Cmp Household Member", filters={"member": ("in", people)}, pluck="parent")
	for name in set(households):
		delete("Cmp Household", name)
	for name in frappe.get_all("Cmp Background Check", filters={"person": ("in", people)}, pluck="name"):
		delete("Cmp Background Check", name)
	for name in people:
		delete("Cmp Person", name)


def delete(doctype: str, name: str) -> None:
	frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)


def get_email(name: str) -> str:
	return f"flow-{name.lower().replace(' ', '-')}@example.com"


def check_site() -> None:
	"""Refuse a site where these users could do harm, or could not sign in."""
	if not frappe.conf.allow_tests:
		frappe.throw("Flow tests need a test site: set allow_tests in its site config.")
	if not frappe.is_setup_complete():
		frappe.throw("Finish the setup wizard of the site first.")
	if frappe.db.get_single_value("System Settings", "enable_two_factor_auth"):
		frappe.throw("Turn two-factor authentication off on the test site: the flow tests cannot read codes.")
