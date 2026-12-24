# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Security card of camp-setup: each line on and off, who sees it, and that it changes no setting."""

from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.core.doctype.system_settings.system_settings import clear_system_settings_cache
from frappe.desk.utils import slug
from frappe.tests import IntegrationTestCase

from campit.accounts import get_address
from campit.setup.security import get_security, send_test_email
from campit.tests.people import make_user

EMAIL, TWO_FACTOR, EMAIL_LINK, MCP, REGISTRATION, API_KEYS = range(6)


class TestSecurityCard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The rollback restores the database, not the cache.
		cls.addClassCleanup(clear_system_settings_cache)
		cls.manager = make_user("Camp Office")
		cls.staff = make_user("Camp Counselor")

	def get_state(self, line: int) -> str:
		return get_security()[line]["state"]

	def set_system_settings(self, **values) -> None:
		frappe.db.set_single_value("System Settings", values)
		clear_system_settings_cache()
		frappe.local.system_settings = None

	def test_the_email_account(self):
		frappe.db.set_value("Email Account", {"default_outgoing": 1}, "default_outgoing", 0)
		with patch.dict(frappe.conf, {"mail_server": None}):
			self.assertEqual(self.get_state(EMAIL), "warning")

			# Without validate, which connects to the mail server.
			account = {"doctype": "Email Account", "name": "Camp Security Test", "enable_outgoing": 1}
			frappe.get_doc({**account, "default_outgoing": 1}).db_insert()
			self.assertEqual(self.get_state(EMAIL), "ok")
			self.assert_names_every_app(get_security())
		with patch.dict(frappe.conf, {"mail_server": "smtp.example.com"}):
			frappe.db.set_value("Email Account", "Camp Security Test", "enable_outgoing", 0)
			self.assertEqual(self.get_state(EMAIL), "ok")

	def test_two_factor_and_the_email_link_that_skips_it(self):
		for on, for_everyone, email_link, two_factor_state, email_link_state in (
			(0, 0, 0, "warning", "ok"),
			(0, 0, 1, "warning", "note"),
			(1, 0, 0, "ok", "ok"),
			(1, 0, 1, "ok", "danger"),
			(1, 1, 0, "warning", "ok"),
		):
			with self.subTest(on=on, for_everyone=for_everyone, email_link=email_link):
				self.set_system_settings(enable_two_factor_auth=on, login_with_email_link=email_link)
				frappe.db.set_value("Role", "All", "two_factor_auth", for_everyone)
				lines = get_security()
				self.assertEqual(lines[TWO_FACTOR]["state"], two_factor_state)
				self.assertEqual(lines[EMAIL_LINK]["state"], email_link_state)
				self.assert_names_every_app(lines)

	def test_the_ways_in_for_ai_apps(self):
		for on, state in ((0, "ok"), (1, "warning")):
			with self.subTest(on=on):
				self.set_system_settings(enable_mcp=on)
				frappe.db.set_single_value("OAuth Settings", "enable_dynamic_client_registration", on)
				lines = get_security()
				self.assertEqual((lines[MCP]["state"], lines[REGISTRATION]["state"]), (state, state))
				self.assert_names_every_app(lines)

	def test_the_api_keys_of_camp_users(self):
		frappe.db.set_value("User", {"api_key": ("is", "set")}, "api_key", None)
		self.assertEqual(self.get_state(API_KEYS), "ok")
		self.assert_names_every_app(get_security())

		frappe.db.set_value("User", "Guest", "api_key", "key-of-no-camp-user")
		self.assertEqual(self.get_state(API_KEYS), "ok")

		frappe.db.set_value("User", self.staff, "api_key", "key-of-camp-staff")
		line = get_security()[API_KEYS]
		self.assertEqual((line["state"], line["status"]), ("warning", "1"))
		self.assertIn("Ruth", line["text"])
		self.assert_names_every_app([line])

		frappe.db.set_value("User", self.staff, "enabled", 0)
		self.assertEqual(self.get_state(API_KEYS), "ok")
		frappe.db.set_value("User", self.staff, "enabled", 1)

	def assert_names_every_app(self, lines: list[dict]) -> None:
		for line in lines:
			self.assertIn("every app on this site", line["text"].lower())

	def test_only_a_system_manager_gets_the_links(self):
		self.assertTrue(all(line["link"] for line in get_security()))
		with self.set_user(self.manager):
			lines = get_security()
			self.assertEqual(len(lines), 6)
			self.assertFalse(any(line["link"] for line in lines))

	def test_the_manual_link_has_its_page(self):
		script = Path(frappe.get_app_path("campit", "cmp_camp", "page", "camp_setup", "camp_setup.js"))
		manual = frappe.get_doc("Workspace", "Camp Manual")
		self.assertIn(f'href="/desk/{slug(manual.name)}"', script.read_text())
		self.assertIn("Security and AI apps", manual.content)

	def test_no_test_email_is_claimed_for_a_demo_site(self):
		with (
			patch.dict(frappe.conf, {"campit_demo": 1}),
			patch.object(frappe, "sendmail") as sendmail,
			self.set_user(self.manager),
		):
			frappe.db.set_global("campit_demo", 1)
			self.assertRaises(frappe.ValidationError, send_test_email)
			sendmail.assert_not_called()

	def test_camp_staff_get_nothing(self):
		with self.set_user(self.staff):
			self.assertRaises(frappe.PermissionError, get_security)
			self.assertRaises(frappe.PermissionError, send_test_email)

	def test_a_test_email_goes_to_the_user_or_says_that_it_did_not(self):
		for status in ("Sent", "Not Sent"):
			queued = frappe.get_doc({"doctype": "Email Queue", "status": status}).insert()
			with (
				self.subTest(status=status),
				self.set_user(self.manager),
				patch.object(queued, "send") as send,
				patch.object(frappe, "sendmail", return_value=queued) as sendmail,
			):
				if status == "Sent":
					self.assertEqual(send_test_email(), get_address(self.manager))
				else:
					self.assertRaises(frappe.ValidationError, send_test_email)
				send.assert_called_once()
				self.assertEqual(sendmail.call_args.kwargs["recipients"], [get_address(self.manager)])
