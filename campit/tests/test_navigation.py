# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What each role finds on the Apps screen, the dock and the workspaces."""

import frappe
from frappe.desk.desktop import get_workspaces
from frappe.tests import IntegrationTestCase

from campit.navigation import extend_bootinfo, has_app_permission

# The users of the test, with their roles.
USERS = {
	"campit-nav-manager@example.com": ["Camp Manager"],
	"campit-nav-nurse@example.com": ["Camp Health"],
	"campit-nav-treasurer@example.com": ["Camp Finance"],
	"campit-nav-office@example.com": ["Desk User"],
	"campit-nav-family@example.com": ["Camp User"],
}
MANAGER, NURSE, TREASURER, OFFICE, FAMILY = USERS


def forget_workspaces() -> None:
	"""The desk reads the workspaces once in a request."""
	frappe.local.request_cache.clear()


class TestNavigation(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for email, roles in USERS.items():
			user = {"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0}
			if not frappe.db.exists("User", email):
				frappe.get_doc(user).insert().add_roles(*roles)

	def get_boot(self, user: str) -> frappe._dict:
		rows = [{"link_to": row.link_to, "hidden": 0} for row in frappe.get_doc("Dock", "campit").items]
		bootinfo = frappe._dict(dock={"campit": rows})
		with self.set_user(user):
			forget_workspaces()
			extend_bootinfo(bootinfo)
		return bootinfo

	def get_rail(self, user: str) -> list[str]:
		return [row["link_to"] for row in self.get_boot(user).dock["campit"] if not row["hidden"]]

	def has_tile(self, user: str) -> bool:
		with self.set_user(user):
			return has_app_permission()

	def test_the_tile_is_for_the_desk_roles(self):
		self.assertEqual(
			[self.has_tile(user) for user in (MANAGER, NURSE, OFFICE, FAMILY, "Administrator")],
			[True, True, False, False, True],
		)

	def test_each_role_finds_its_modules(self):
		self.assertEqual(self.get_rail(MANAGER), ["Camp", "Camp Staff"])
		self.assertEqual(self.get_rail(NURSE), ["Camp Health"])
		self.assertEqual(self.get_rail(OFFICE), [])
