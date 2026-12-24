# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may do what in CampIT: its roles, and how a user gets them.

An app role has no permission row on any doctype: its users read and write only through CampIT's own methods,
which check the household, the cabin or the job.
"""

import frappe
from frappe.permissions import is_system_user

DESK_ROLES = ("Camp Manager", "Camp Finance", "Camp Health", "Camp Safeguarding")
APP_ROLES = ("Camp Gate", "Camp Staff", "Camp User")
# A role profile for each job at camp.
ROLE_PROFILES = {
	"Camp Director": DESK_ROLES,
	"Camp Office": ("Camp Manager",),
	"Camp Treasurer": ("Camp Finance",),
	"Camp Nurse": ("Camp Health", "Camp Staff"),
	"Camp Counselor": ("Camp Staff", "Camp User"),
	"Camp Gate Volunteer": ("Camp Gate", "Camp Staff"),
	"Camp Family": ("Camp User",),
}


def add_missing_roles() -> None:
	"""Make the roles and role profiles that the site does not have. The others stay as the camp has them.

	It runs before the doctypes of an install or a migrate come in. Frappe makes each role that it meets in a
	permission row, and makes it without two-factor sign-in.
	"""
	for role in (*DESK_ROLES, *APP_ROLES):
		if not frappe.db.exists("Role", role):
			is_desk_role = int(role in DESK_ROLES)
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role,
					"desk_access": is_desk_role,
					"two_factor_auth": is_desk_role,
				}
			).insert(ignore_permissions=True)

	for profile, roles in ROLE_PROFILES.items():
		if not frappe.db.exists("Role Profile", profile):
			frappe.get_doc(
				{
					"doctype": "Role Profile",
					"role_profile": profile,
					"roles": [{"role": role} for role in roles],
				}
			).insert(ignore_permissions=True)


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
