# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family, staff or gate user reads no Campit record through Frappe's own API.

So `getdoc`, `get_docinfo` and `/api/resource` never give them a record, or a staff comment on it.
"""

import frappe
from frappe.tests import IntegrationTestCase

APP_ROLES = ("Camp User", "Camp Staff", "Camp Gate")
USER = "campit-api-family@example.com"


def get_readable(doctypes: list[str], user: str) -> list[str]:
	return [doctype for doctype in doctypes if frappe.has_permission(doctype, "read", user=user)]


class TestAppRolesOverRest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		user = {"doctype": "User", "email": USER, "first_name": "Rest", "send_welcome_email": 0}
		cls.user = frappe.db.get_value("User", {"email": USER}) or frappe.get_doc(user).insert().name
		frappe.get_doc("User", cls.user).add_roles(
			*(role for role in APP_ROLES if frappe.db.exists("Role", role))
		)

	def test_no_campit_doctype_is_readable(self):
		modules = frappe.get_module_list("campit")
		doctypes = frappe.get_all("DocType", filters={"module": ("in", modules), "istable": 0}, pluck="name")
		self.assertEqual(get_readable(doctypes, self.user), [])

	def test_a_readable_doctype_is_found(self):
		self.assertEqual(get_readable(["ToDo"], self.user), ["ToDo"])
