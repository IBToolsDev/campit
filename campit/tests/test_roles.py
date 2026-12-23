# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Camp roles, how a user gets them beside the roles that they have, and where a user lands after sign-in."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.website.utils import get_home_page

from campit.roles import APP_ROLES, DESK_ROLES, grant_camp_access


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

	def test_a_user_of_the_web_app_lands_on_it(self):
		user = self.make_user()
		grant_camp_access(user, "Camp Family")
		with self.set_user(user):
			self.assertEqual(get_home_page(), "camp")

	def test_an_office_user_does_not_land_on_the_web_app(self):
		"""The Administrator has every role, and a director can be a parent too."""
		director = self.make_user()
		grant_camp_access(director, "Camp Director")
		grant_camp_access(director, "Camp Family")
		for user in ("Administrator", director):
			with self.subTest(user), self.set_user(user):
				self.assertNotEqual(get_home_page(), "camp")
