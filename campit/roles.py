# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may do what in CampIT: its roles, and how a user gets them.

The roles and the role profiles are fixtures (campit/fixtures). An app role has no permission row on any
doctype: its users read and write only through CampIT's own methods, which check the household, the cabin or
the job.
"""

import frappe
from frappe.permissions import is_system_user

DESK_ROLES = ("Camp Manager", "Camp Finance", "Camp Health", "Camp Safeguarding")
APP_ROLES = ("Camp Gate", "Camp Staff", "Camp User")


def grant_camp_access(user: str, profile: str) -> None:
	"""Give *user* the roles of the role profile *profile*, such as Camp Family. They keep every role they have.

	Each save of a User removes the roles that none of its role profiles gives. So a user with a profile gets
	this one beside it, and a user without one gets only its roles. The caller checks who may do this.
	"""
	doc = frappe.get_doc("User", user, for_update=True)
	if doc.role_profiles:
		doc.append("role_profiles", {"role_profile": profile})
	else:
		doc.append_roles(*[row.role for row in frappe.get_cached_doc("Role Profile", profile).roles])
	doc.save(ignore_permissions=True)


def get_home_page(user: str) -> str | None:
	"""/camp for a user of the web app after sign-in; None lets Frappe choose.

	Frappe's role_home_page hook would send the Administrator there too, who has every role, and a director
	who is also a parent.
	"""
	if is_system_user(user) or not set(APP_ROLES) & set(frappe.get_roles(user)):
		return None
	return "camp"
