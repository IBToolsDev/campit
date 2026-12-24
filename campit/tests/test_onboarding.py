# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The checklist "Get your camp ready": a camp manager can open each step and finish it."""

import frappe
from frappe.desk.desktop import update_onboarding_step
from frappe.desk.doctype.module_onboarding.module_onboarding import get_permitted_onboardings
from frappe.tests import IntegrationTestCase

from campit.tests.people import make_household, make_person, make_user

ONBOARDING = "Camp Get Your Camp Ready"


class TestGetYourCampReady(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.manager = make_user("Camp Office")
		cls.steps = frappe.get_doc("Module Onboarding", ONBOARDING).get_steps()

	def test_the_office_sees_it_and_camp_staff_do_not(self):
		for profile, seen in (("Camp Office", ONBOARDING), ("Camp Counselor", None)):
			with self.subTest(profile=profile), self.set_user(make_user(profile)):
				self.assertEqual(get_permitted_onboardings().get("Cmp Camp"), seen)

	def test_a_system_manager_who_is_no_camp_manager_does_not_see_the_card(self):
		user = make_user("Camp Family")
		frappe.get_doc("User", user).add_roles("System Manager")
		onboarding = frappe.get_doc("Module Onboarding", ONBOARDING)

		with self.set_user(user):
			# What Frappe asks before it puts the card on a workspace.
			self.assertFalse(set(onboarding.get_allowed_roles()) & set(frappe.get_roles()))

	def test_a_camp_manager_may_open_each_step(self):
		with self.set_user(self.manager):
			for step in self.steps:
				with self.subTest(step=step.name):
					if step.action == "Go to Page":
						self.assertTrue(frappe.get_doc("Page", step.path).is_permitted())
					else:
						action = "create" if step.action == "Create Entry" else "write"
						self.assertTrue(frappe.has_permission(step.reference_document, action))

	def test_a_camp_manager_finishes_it(self):
		make_household("Testfamily", {make_person("Anna", age=40).name: "Adult"})
		with self.set_user(self.manager):
			for step in self.steps:
				update_onboarding_step(step.name, "is_complete", 1)
		self.assertTrue(frappe.db.get_value("Module Onboarding", ONBOARDING, "is_complete"))
