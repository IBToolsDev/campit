# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The users that the flow tests (flow_tests/) sign in as: one for each Camp role and each role profile.

The flow tests run outside the site, so they call this module with bench execute. It works only on a site
that allows tests.
"""

import frappe

from campit.roles import APP_ROLES, DESK_ROLES


def make(password: str) -> None:
	"""Make the users anew, all with *password*."""
	check_site()
	remove()

	accounts = {role: {"roles": [{"role": role}]} for role in (*DESK_ROLES, *APP_ROLES)}
	for profile in frappe.get_all("Role Profile", filters={"name": ("like", "Camp %")}, pluck="name"):
		accounts[profile] = {"role_profiles": [{"role_profile": profile}]}

	# Frappe refuses more than 60 new users in an hour, which a few runs of the tests would pass.
	frappe.local.conf.throttle_user_limit = 10_000
	for name, access in accounts.items():
		frappe.get_doc(
			{
				"doctype": "User",
				"email": get_email(name),
				"first_name": name,
				"new_password": password,
				"send_welcome_email": 0,
				**access,
			}
		).insert()


def remove() -> None:
	"""Remove the users and the contacts that Frappe made for them."""
	check_site()
	emails = ("like", get_email("%"))
	for doctype, field in (("Contact", "user"), ("User", "name")):
		for name in frappe.get_all(doctype, filters={field: emails}, pluck="name"):
			frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)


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
