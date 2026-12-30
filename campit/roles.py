# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may do what in Campit: its roles, and how a user gets them.

An app role has no permission row on any doctype: its users read and write only through Campit's own methods,
which check the household, the cabin or the job.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.permissions import is_system_user
from frappe.utils import comma_and, escape_html

DESK_ROLES = ("Camp Manager", "Camp Finance", "Camp Health", "Camp Safeguarding")
APP_ROLES = ("Camp Gate", "Camp Staff", "Camp User")
# What a parent has, and a counselor too: their own family stays theirs.
FAMILY_ROLE, FAMILY_PROFILE, STAFF_PROFILE = "Camp User", "Camp Family", "Camp Counselor"
STAFF_ROLE, GATE_ROLE, GATE_PROFILE = "Camp Staff", "Camp Gate", "Camp Gate Volunteer"
# A role profile for each job at camp.
ROLE_PROFILES = {
	"Camp Director": DESK_ROLES,
	"Camp Office": ("Camp Manager",),
	"Camp Treasurer": ("Camp Finance",),
	"Camp Nurse": ("Camp Health", STAFF_ROLE),
	STAFF_PROFILE: (STAFF_ROLE, FAMILY_ROLE),
	GATE_PROFILE: (GATE_ROLE, STAFF_ROLE),
	FAMILY_PROFILE: (FAMILY_ROLE,),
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
		if profile not in get_profiles(doc):
			doc.append("role_profiles", {"role_profile": profile})
	else:
		doc.append_roles(*get_profile_roles(profile))
	doc.save(ignore_permissions=True)


def take_camp_access(user: str, profile: str, keep: str | None = None) -> set[str]:
	"""Take the role profile *profile* and its roles from *user*, but never Camp User: a family stays a family.

	They keep every other profile and role. Without a role profile nothing says for which job a role came, so they also
	keep the role *keep*, which can be for another job. Returns the roles that they still have because another profile
	gives them. Only a System Manager can change that. The caller checks who may do this.
	"""
	doc = frappe.get_doc("User", user, for_update=True)
	is_family = any(row.role == FAMILY_ROLE for row in doc.roles)
	taken = get_profile_roles(profile) - {FAMILY_ROLE, keep}
	others = [row for row in doc.role_profiles if row.role_profile != profile]
	given = {role for other in others for role in get_profile_roles(other.role_profile)}

	doc.role_profiles = others
	if others:
		# Frappe gives them the roles of these profiles, and no other one.
		if is_family and FAMILY_ROLE not in given:
			doc.append("role_profiles", {"role_profile": FAMILY_PROFILE})
	else:
		doc.roles = [row for row in doc.roles if row.role not in taken]
	doc.save(ignore_permissions=True)
	return taken & given


def tell_of_kept_roles(name: str, kept: set[str]) -> None:
	"""Tell the office about the roles that `take_camp_access` could not take from the person with *name*."""
	frappe.msgprint(
		_(
			"{0} still has the role {1}, because another role profile gives it. Ask a System Manager to change the role profiles of this account."
		).format(frappe.bold(escape_html(name)), comma_and(sorted(kept), add_quotes=False)),
		title=_("The access is not taken away"),
		indicator="orange",
	)


def get_profiles(user: Document) -> list[str]:
	return [row.role_profile for row in user.role_profiles]


def get_profile_roles(profile: str) -> set[str]:
	return {row.role for row in frappe.get_cached_doc("Role Profile", profile).roles}


def get_home_page(user: str) -> str | None:
	"""Where *user* lands after sign-in: the desk for the office, /camp for the web app's users.

	Frappe asks only the last installed app that has this hook. So for everyone else, guests too, the answer is
	the one of the app before Campit, such as the front page of a website builder. None lets Frappe choose.
	"""
	roles = set(frappe.get_roles(user))
	if is_system_user(user) and roles & set(DESK_ROLES):
		return "desk"
	if not is_system_user(user) and roles & set(APP_ROLES):
		return "camp"

	methods = frappe.get_hooks("get_website_user_home_page")
	if others := methods[: methods.index("campit.roles.get_home_page")]:
		return frappe.get_attr(others[-1])(user)
	pages = frappe.get_hooks("website_user_home_page")
	return pages[-1] if pages else None
