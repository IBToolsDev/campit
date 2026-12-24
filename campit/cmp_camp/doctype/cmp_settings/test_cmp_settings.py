# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp's settings: what a new site has, what they refuse, who reads them, and the payment switch."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_time

from campit.cmp_camp.doctype.cmp_settings.cmp_settings import is_shared_site, save_defaults
from campit.cmp_camp.readiness import refresh_everyone
from campit.payment_mode import is_online, is_paid, require_paid
from campit.tests.people import make_user


class TestCmpSettings(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# After the rollback, which leaves the cache as the last test made it.
		cls.addClassCleanup(frappe.clear_document_cache, "Cmp Settings")

	def test_a_new_site_is_free_before_and_after_its_defaults_are_saved(self):
		frappe.db.delete("Singles", {"doctype": "Cmp Settings"})
		frappe.clear_document_cache("Cmp Settings")
		self.assertFalse(is_paid())

		save_defaults()
		settings = frappe.db.get_singles_dict("Cmp Settings")
		self.assertEqual((settings.payment_mode, settings.adult_age), ("Free", "18"))
		self.assertEqual(get_time(settings.breakfast_time).hour, 8)
		self.assertFalse(is_paid())

	def test_a_site_of_other_apps_that_takes_no_new_accounts_stays_closed(self):
		module = "campit.cmp_camp.doctype.cmp_settings.cmp_settings"
		for is_shared, disable_signup, is_open in ((False, 1, "1"), (True, 1, "0"), (True, 0, "1")):
			with (
				self.subTest(is_shared=is_shared, disable_signup=disable_signup),
				patch(f"{module}.is_shared_site", return_value=is_shared),
				patch("frappe.get_website_settings", return_value=disable_signup),
			):
				frappe.db.delete("Singles", {"doctype": "Cmp Settings"})
				frappe.clear_document_cache("Cmp Settings")
				save_defaults()
				settings = frappe.db.get_singles_dict("Cmp Settings")
				self.assertEqual(settings.allow_family_accounts, is_open)

	def test_a_site_is_shared_beside_an_app_that_campit_does_not_need(self):
		ours = ["frappe", "payments", "campit"]
		with patch("frappe.get_installed_apps", return_value=ours):
			self.assertFalse(is_shared_site())
		with patch("frappe.get_installed_apps", return_value=[*ours, "another_app"]):
			self.assertTrue(is_shared_site())

	def test_the_payment_mode_decides_who_may_ask_for_money(self):
		for mode, paid, online in (
			("Free", False, False),
			("Pay at Camp", True, False),
			("Online", True, True),
		):
			with self.subTest(mode), self.change_settings("Cmp Settings", payment_mode=mode):
				self.assertEqual((is_paid(), is_online()), (paid, online))
				if paid:
					require_paid()
				else:
					self.assertRaises(frappe.ValidationError, require_paid)

	def test_a_value_that_would_break_the_app_is_refused(self):
		for field, value in (
			("brand_color", "red; background: url(https://example.com)"),
			("brand_color", "#12"),
			("logo", "/private/files/logo.png"),
			("adult_age", 0),
			("adult_age", 180),
			("school_year_start_month", "Augustus"),
			("give_url", "javascript://example.com/%0aalert(1)"),
			("payment_mode", "Sometimes"),
		):
			with self.subTest(field=field, value=value):
				settings = frappe.get_doc("Cmp Settings").update({field: value})
				self.assertRaises(frappe.ValidationError, settings.save)

	def test_another_adult_age_or_season_refreshes_the_registrations(self):
		"""Who is a child decides which forms and staff checks someone needs, and the season which of them count."""
		for field, value, is_queued in (
			("camp_name", "Pine Hollow", False),
			("adult_age", 21, True),
			("season_start_month", "March", True),
		):
			settings = frappe.get_doc("Cmp Settings")
			with self.subTest(field), patch("frappe.enqueue") as enqueue:
				settings.update({field: value}).save()
				jobs = [call.args[0] for call in enqueue.call_args_list]
				self.assertEqual(refresh_everyone in jobs, is_queued)

	def test_each_setting_says_what_it_does(self):
		unexplained = [
			field.fieldname
			for field in frappe.get_meta("Cmp Settings").fields
			if field.fieldtype not in ("Section Break", "Column Break") and not field.description
		]
		self.assertEqual(unexplained, [])

	def test_only_the_camp_manager_changes_them(self):
		for profile, may_read, may_write in (
			("Camp Office", True, True),
			("Camp Treasurer", True, False),
			("Camp Nurse", True, False),
			("Camp Family", False, False),
		):
			with self.subTest(profile), self.set_user(make_user(profile)):
				self.assertEqual(bool(frappe.has_permission("Cmp Settings", "read")), may_read)
				self.assertEqual(bool(frappe.has_permission("Cmp Settings", "write")), may_write)
