# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Camp roles, how a user gets them beside the roles that they have, and where a user lands after sign-in."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.website.utils import get_home_page, get_home_page_via_hooks

from campit.roles import APP_ROLES, DESK_ROLES, add_missing_roles, grant_camp_access


class TestRoles(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The role and the role profile that another app on the site gives its members.
		member = {"doctype": "Role", "role_name": "Test Choir Member", "desk_access": 0}
		frappe.get_doc(member).insert(ignore_if_duplicate=True)
		profile = {
			"doctype": "Role Profile",
			"role_profile": "Test Choir",
			"roles": [{"role": member["role_name"]}],
		}
		frappe.get_doc(profile).insert(ignore_if_duplicate=True)

	def make_user(self, **values) -> str:
		"""A new user with *values* and no welcome email."""
		email = f"{frappe.generate_hash(length=10)}@example.com"
		user = {"doctype": "User", "email": email, "first_name": "Ruth", "send_welcome_email": 0, **values}
		return frappe.get_doc(user).insert().name

	def assertRolesAfterSave(self, user: str, roles: set[str]):
		"""*user* has exactly *roles*, also after someone saves the User again."""
		for _ in range(2):
			self.assertEqual({row.role for row in frappe.get_doc("User", user).roles}, roles)
			frappe.get_doc("User", user).save()

	def test_only_an_office_role_opens_the_desk_and_asks_for_two_factor(self):
		on_site = frappe.get_all(
			"Role", filters={"name": ("like", "Camp %")}, fields=["name", "desk_access", "two_factor_auth"]
		)
		self.assertEqual(
			{role.name: (role.desk_access, role.two_factor_auth) for role in on_site},
			{**dict.fromkeys(DESK_ROLES, (1, 1)), **dict.fromkeys(APP_ROLES, (0, 0))},
		)

	def get_profile_roles(self, profile: str) -> list[str]:
		return [row.role for row in frappe.get_doc("Role Profile", profile).roles]

	def test_an_update_keeps_what_the_camp_changed(self):
		frappe.db.set_value("Role", "Camp Staff", "two_factor_auth", 1)
		self.addCleanup(frappe.db.set_value, "Role", "Camp Staff", "two_factor_auth", 0)
		office = frappe.get_doc("Role Profile", "Camp Office")
		office.append("roles", {"role": "Camp Finance"}).insert()
		self.addCleanup(office.roles[-1].delete)

		add_missing_roles()
		self.assertTrue(frappe.db.get_value("Role", "Camp Staff", "two_factor_auth"))
		self.assertEqual(self.get_profile_roles("Camp Office"), ["Camp Manager", "Camp Finance"])

	def test_an_update_adds_a_role_and_a_profile_that_are_missing(self):
		with patch.multiple(
			"campit.roles",
			DESK_ROLES=("Test Chef",),
			APP_ROLES=("Test Cook",),
			ROLE_PROFILES={"Test Kitchen": ("Test Chef", "Test Cook")},
		):
			for _ in range(2):
				add_missing_roles()
		for role, is_desk_role in (("Test Chef", 1), ("Test Cook", 0)):
			values = frappe.db.get_value("Role", role, ["desk_access", "two_factor_auth"])
			self.assertEqual(values, (is_desk_role, is_desk_role))
		self.assertEqual(self.get_profile_roles("Test Kitchen"), ["Test Chef", "Test Cook"])

	def test_a_member_of_another_app_keeps_its_role(self):
		user = self.make_user(role_profiles=[{"role_profile": "Test Choir"}])
		grant_camp_access(user, "Camp Family")
		self.assertRolesAfterSave(user, {"Test Choir Member", "Camp User"})

	def test_a_user_with_roles_of_their_own_keeps_them(self):
		user = self.make_user(roles=[{"role": "Test Choir Member"}])
		grant_camp_access(user, "Camp Counselor")
		self.assertRolesAfterSave(user, {"Test Choir Member", "Camp Staff", "Camp User"})
		self.assertFalse(frappe.get_doc("User", user).role_profiles)

	def test_a_second_grant_changes_nothing(self):
		for values in ({}, {"role_profiles": [{"role_profile": "Test Choir"}]}):
			with self.subTest(values):
				user = self.make_user(**values)
				grant_camp_access(user, "Camp Family")
				roles = frappe.get_roles(user)
				grant_camp_access(user, "Camp Family")
				self.assertCountEqual(frappe.get_roles(user), roles)
				self.assertLessEqual(len(frappe.get_doc("User", user).role_profiles), 2)

	def test_each_camp_user_lands_where_they_work(self):
		"""Also on a site with two apps, whose website has a front page of its own. A director can be a parent."""
		director, parent = self.make_user(), self.make_user()
		grant_camp_access(director, "Camp Director")
		for user in (director, parent):
			grant_camp_access(user, "Camp Family")
		with self.change_settings("Website Settings", home_page="login"):
			for user, home in ((director, "desk"), (parent, "camp")):
				with self.subTest(home), self.set_user(user):
					self.assertEqual(get_home_page(), home)

	def test_the_front_page_of_another_app_stays_for_everyone_else(self):
		"""Frappe asks only the last installed app, which can be Campit."""
		hook, own = "get_website_user_home_page", "campit.roles.get_home_page"
		builder = f"{__name__}.get_front_page"
		for hooks, home in (
			({hook: [builder, own]}, "our-church"),
			({hook: [own], "website_user_home_page": ["our-school"]}, "our-school"),
		):
			with self.subTest(hooks), self.set_user("Guest"), self.patch_hooks(hooks):
				self.assertEqual(get_home_page_via_hooks(), home)


def get_front_page(user: str) -> str:
	"""What another app answers Frappe."""
	return "our-church"
