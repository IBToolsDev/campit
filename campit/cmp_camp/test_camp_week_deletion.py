# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The office deletes a camp week that somebody made by mistake, and no other one."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.model.rename_doc import get_link_fields
from frappe.tests import IntegrationTestCase
from frappe.utils import nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import CAN_SEND, make_session
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.people import make_person, make_user


class TestDelete(IntegrationTestCase):
	def setUp(self):
		self.enterContext(patch(CAN_SEND, return_value=True))
		self.office = make_user("Camp Office")
		# A camp week of the test can have the number of one that is gone.
		frappe.db.delete("Version", {"ref_doctype": "Cmp Session"})

	def delete(self, session, user: str | None = None) -> str | None:
		"""Delete *session* as the list does. Returns the words of a refusal."""
		with self.set_user(user or self.office):
			try:
				client.delete("Cmp Session", session.name)
			except frappe.ValidationError as refusal:
				return str(refusal)

	def test_one_that_nobody_ever_saw_goes(self):
		session = make_session(
			schedule=[{"description": "Canoeing", "start": f"{nowdate()} 08:00:00"}]
		).insert()
		session.update({"title": "Typo", "capacity": 40}).save(ignore_version=False)
		self.assertIsNone(self.delete(session))
		self.assertFalse(frappe.db.exists("Cmp Session", session.name))
		self.assertFalse(frappe.db.exists("Cmp Session Schedule", {"parent": session.name}))

	def test_one_that_families_could_see_stays(self):
		published = make_session(capacity=40, publish=1).insert()
		self.assertIn("Take out the tick Publish", self.delete(published))

		later = make_session(capacity=40).insert()
		later.update({"publish": 1}).save(ignore_version=False)
		for session in (published, later):
			session.update({"publish": 0}).save(ignore_version=False)
			refusal = self.delete(session)
			self.assertIn("families could see it.", refusal)
			self.assertNotIn("Take out the tick", refusal)
			self.assertTrue(frappe.db.exists("Cmp Session", session.name))

	def test_one_to_which_something_belongs_stays_and_the_refusal_does_not_say_what(self):
		"""So it says the same about a confidential incident, of which a Camp Manager may not know."""
		links = [link for link in get_link_fields("Cmp Session") if link.parent.startswith("Cmp ")]
		self.assertGreater(len(links), 10)
		refusals = set()
		for link in links:
			session = make_session(title="Junior Week").insert()
			other = frappe.new_doc(link.parent, **{link.fieldname: session.name})
			other.name = frappe.generate_hash()
			other.db_insert()
			with self.subTest(doctype=link.parent):
				refusals.add(self.delete(session))
				self.assertTrue(frappe.db.exists("Cmp Session", session.name))
		[refusal] = refusals
		self.assertIn("something belongs to it already", refusal)

	def test_a_registration_in_any_status_keeps_it(self):
		for status in frappe.get_meta("Cmp Registration").get_field("status").options.split("\n"):
			session = make_session().insert()
			registration = make_registration(
				session, make_person("Ben", 9), by_code=False, override_reason="A test"
			)
			registration.db_set("status", status)
			with self.subTest(status=status):
				self.assertIn("something belongs to it already", self.delete(session))

	def test_nobody_else_deletes_one(self):
		session = make_session().insert()
		users = [make_user("Camp Family")]
		for role in (*DESK_ROLES, *APP_ROLES):
			if role != "Camp Manager":
				users.append(make_user("Camp Family"))
				frappe.get_doc("User", users[-1]).add_roles(role)
		for user in (*users, "Guest"):
			with self.subTest(roles=frappe.get_roles(user)):
				self.assertRaises(frappe.PermissionError, self.delete, session, user)
		self.assertTrue(frappe.db.exists("Cmp Session", session.name))
