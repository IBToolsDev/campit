# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The history of a person and a household, and what of it a reader without the right, or a family, sees."""

from unittest.mock import patch

import frappe
from frappe.desk.form.load import getdoc
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.connections import get_open_count
from campit.tests.people import make_household, make_person, make_user


class TestHistory(RegistrationTestCase):
	def setUp(self):
		super().setUp()
		self.family = make_user("Camp Family")
		mother = make_person("Ruth", 40, user=self.family)
		self.child = make_person("Anna", 10).name
		self.household = make_household("Testfamily", {mother.name: "Adult", self.child: "Child"}).name
		child = frappe.get_doc("Cmp Person", self.child)
		for weeks in (1, 2, 3):
			start = add_days(nowdate(), 7 * weeks)
			session = make_open_session(start_date=start, end_date=add_days(start, 4))
			make_registration(session, child, household=self.household)
		self.addCleanup(frappe.set_user, "Administrator")

	def tearDown(self):
		# Frappe's get_open_count limits the session's statements to 1 second, meant to end with the request.
		frappe.db.set_execution_timeout(0)
		super().tearDown()

	def count_for(self, user: str, doctype: str, name: str) -> dict:
		frappe.set_user(user)
		found = get_open_count(doctype, name, ["Cmp Registration"])["count"]
		return {row["doctype"]: row["count"] for row in found.get("external_links_found", [])}

	def test_the_office_counts_three_registrations_of_the_person_and_the_household(self):
		for doctype, name in (("Cmp Person", self.child), ("Cmp Household", self.household)):
			self.assertEqual(self.count_for(make_user("Camp Office"), doctype, name), {"Cmp Registration": 3})

	def test_the_dashboards_list_the_registrations(self):
		for doctype in ("Cmp Person", "Cmp Household"):
			groups = frappe.get_meta(doctype).get_dashboard_data().transactions
			self.assertIn("Cmp Registration", [item for group in groups for item in group["items"]])

	def test_a_reader_without_the_right_gets_no_count(self):
		"""Camp Safeguarding opens a person, and may not read registrations."""
		# No role profile gives this role alone.
		user = make_user("Camp Family")
		frappe.get_doc("User", user).update(
			{"role_profiles": [], "roles": [{"role": "Camp Safeguarding"}]}
		).save()
		self.assertEqual(self.count_for(user, "Cmp Person", self.child), {})

	def test_the_count_uses_the_readers_rights(self):
		with patch("frappe.get_list", wraps=frappe.get_list) as get_list:
			self.count_for(make_user("Camp Office"), "Cmp Person", self.child)
		self.assertIn("Cmp Registration", [call.args[0] for call in get_list.call_args_list if call.args])

	def test_a_parent_opens_neither_the_childs_page_nor_the_notes_on_it(self):
		frappe.get_doc("Cmp Person", self.child).add_comment("Comment", "A note of the staff")
		frappe.set_user(self.family)

		self.assertRaises(frappe.PermissionError, getdoc, "Cmp Person", self.child)
		self.assertRaises(
			frappe.PermissionError,
			frappe.client.get_list,
			"Comment",
			filters={"reference_doctype": "Cmp Person", "reference_name": self.child},
		)
