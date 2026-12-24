# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Setting up a camp: in the setup wizard, and on the page camp-setup of a site already in use."""

import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from campit.setup import wizard
from campit.tests.people import make_user

QUESTIONS = Path(frappe.get_app_path("campit", "public", "js", "setup_wizard.js"))
ANSWERS = {"camp_name": "Pine Lake Camp", "camp_type": "Resident Camp", "payment_mode": "Free"}


class TestSetup(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The rollback restores the database, not the cache.
		cls.addClassCleanup(frappe.clear_document_cache, "Cmp Settings")
		cls.manager = make_user("Camp Office")
		cls.staff = make_user("Camp Counselor")
		cls.system_manager = make_user("Camp Family")
		frappe.get_doc("User", cls.system_manager).add_roles("System Manager")
		cls.gateway = "Camp Setup Test"
		frappe.get_doc({"doctype": "Payment Gateway", "gateway": cls.gateway}).insert(
			ignore_if_duplicate=True
		)

	def setUp(self):
		super().setUp()
		settings = self.get_settings()
		settings.update(
			{
				"camp_name": None,
				"phone": None,
				"payment_mode": "Free",
				"payment_gateway": None,
				"is_set_up": 0,
			}
		)
		settings.save()

	def get_settings(self):
		return frappe.get_doc("Cmp Settings")

	def test_each_camp_type_brings_its_defaults(self):
		for camp_type, cabin_label, health_center, codes, medicine_times in (
			("Resident Camp", "Cabin", 1, 0, 4),
			("Day Camp", "Group", 1, 1, 1),
			("Family Camp", "Lodge Room", 0, 0, 4),
			("Weekend Retreats", "Room", 0, 0, 4),
			("Several Kinds", "Cabin", 1, 0, 4),
		):
			with self.subTest(camp_type=camp_type):
				wizard.apply_setup({**ANSWERS, "camp_type": camp_type})

				settings = self.get_settings()
				self.assertEqual((settings.camp_name, settings.camp_type), ("Pine Lake Camp", camp_type))
				self.assertEqual(settings.cabin_label, cabin_label)
				self.assertEqual(
					(settings.enable_health_center, settings.security_codes), (health_center, codes)
				)
				self.assertEqual(sum(bool(settings.get(time)) for time in wizard.PASS_TIMES), medicine_times)
				self.assertTrue(settings.lunch_time)
				self.assertTrue(settings.is_set_up)

	def test_a_second_run_changes_nothing(self):
		wizard.apply_setup({**ANSWERS, "camp_type": "Day Camp"})
		ignored = {"modified": None}
		first = {**self.get_settings().as_dict(), **ignored}

		wizard.apply_setup({**ANSWERS, "camp_type": "Day Camp"})

		self.assertEqual({**self.get_settings().as_dict(), **ignored}, first)

	def test_each_answer_about_payments(self):
		for payment_mode, gateway, saved_mode, saved_gateway in (
			("Free", None, "Free", None),
			(None, None, "Free", None),
			("Free", self.gateway, "Free", None),
			("Pay at Camp", self.gateway, "Pay at Camp", None),
			("Online", self.gateway, "Online", self.gateway),
			("Online", None, "Online", None),
		):
			with self.subTest(payment_mode=payment_mode, gateway=gateway):
				wizard.apply_setup({**ANSWERS, "payment_mode": payment_mode, "payment_gateway": gateway})

				settings = self.get_settings()
				self.assertEqual(
					(settings.payment_mode, settings.payment_gateway), (saved_mode, saved_gateway)
				)

	def test_a_wrong_answer_changes_nothing(self):
		for answer in (
			{"camp_name": "  "},
			{"camp_type": None},
			{"camp_type": "Space Camp"},
			{"phone": "call us"},
			{"payment_mode": "Sometimes"},
			{"payment_mode": "Online", "payment_gateway": "No Such Gateway"},
		):
			with self.subTest(answer=answer):
				self.assertRaises(frappe.ValidationError, wizard.apply_setup, {**ANSWERS, **answer})
				self.assertFalse(self.get_settings().is_set_up)

	def test_the_setup_wizard_sets_up_the_camp(self):
		wizard.setup_wizard_complete(frappe._dict(ANSWERS, language="English", country="United States"))

		self.assertEqual(self.get_settings().camp_name, "Pine Lake Camp")

	def test_the_wizard_of_another_app_changes_nothing(self):
		for args in (None, {}, {"company_name": "Pine Lake", "country": "United States"}):
			with self.subTest(args=args):
				wizard.setup_wizard_complete(args)
				self.assertFalse(self.get_settings().is_set_up)

	def test_the_sample_camp_is_made_only_when_asked_for(self):
		with patch.object(frappe, "enqueue") as enqueue:
			wizard.setup_wizard_complete({**ANSWERS, "add_sample_camp": 0})
			enqueue.assert_not_called()

			wizard.setup_wizard_complete({**ANSWERS, "add_sample_camp": 1})
			self.assertEqual(enqueue.call_args.args, ("campit.setup.sample_data.create_sample_data",))

	def test_a_camp_manager_answers_the_questions_once(self):
		with self.set_user(self.manager):
			setup = wizard.get_setup()
			self.assertEqual((setup["is_set_up"], setup["is_camp_manager"]), (False, True))
			self.assertIn(self.gateway, setup["payment_gateways"])

			# A page sends an object as text.
			wizard.save_setup(frappe.as_json({**ANSWERS, "camp_type": "Family Camp"}))
			self.assertTrue(wizard.get_setup()["is_set_up"])
			self.assertRaises(frappe.ValidationError, wizard.save_setup, ANSWERS)
		self.assertEqual(self.get_settings().camp_type, "Family Camp")

	def test_a_camp_manager_adds_no_sample_camp(self):
		with self.set_user(self.manager), patch.object(frappe, "enqueue") as enqueue:
			answers = {**ANSWERS, "add_sample_camp": 1}
			self.assertRaises(frappe.PermissionError, wizard.save_setup, answers)
			enqueue.assert_not_called()

	def test_a_system_manager_who_is_no_camp_manager_finishes_the_setup(self):
		roles = set(frappe.get_roles(self.system_manager))
		with self.set_user(self.system_manager):
			frappe.clear_messages()
			self.assertFalse(wizard.get_setup()["is_camp_manager"])
			# A message would open as an error dialog over the page.
			self.assertFalse(frappe.get_message_log())

			wizard.save_setup(ANSWERS)
			wizard.become_camp_manager()
			self.assertTrue(wizard.get_setup()["is_camp_manager"])
		self.assertEqual(set(frappe.get_roles(self.system_manager)), roles | {"Camp Manager"})

	def test_only_a_system_manager_takes_the_role_of_camp_manager(self):
		for user in (self.manager, self.staff):
			with self.subTest(user=user), self.set_user(user):
				self.assertRaises(frappe.PermissionError, wizard.become_camp_manager)

	def test_the_phone_number_of_the_camp_is_optional(self):
		wizard.apply_setup({**ANSWERS, "phone": " +1 555 010 0199 "})
		self.assertEqual(self.get_settings().phone, "+1 555 010 0199")

		wizard.apply_setup(ANSWERS)
		self.assertFalse(self.get_settings().phone)

	def test_camp_staff_have_no_camp_setup(self):
		with self.set_user(self.staff):
			self.assertRaises(frappe.PermissionError, wizard.get_setup)
			self.assertRaises(frappe.PermissionError, wizard.save_setup, ANSWERS)
			self.assertFalse(frappe.get_doc("Page", "camp-setup").is_permitted())

	def test_the_questions_offer_what_the_settings_take(self):
		offered = set(re.findall(r'value: "([^"]+)"', QUESTIONS.read_text()))
		meta = frappe.get_meta("Cmp Settings")
		self.assertEqual(
			offered, {*wizard.get_presets(), *meta.get_field("payment_mode").options.split("\n")}
		)
