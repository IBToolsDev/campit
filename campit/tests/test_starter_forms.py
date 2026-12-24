# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The forms that a camp starts with: which camp gets which, and that they wait for a yes of the camp."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import strip_html

from campit.cmp_camp.required_forms import get_required_forms
from campit.setup.sample_data import delete_all_data, get_own_counts
from campit.setup.starter_forms import STAFF_AGREEMENT, STAFF_FORMS, add_staff_forms, add_starter_forms
from campit.setup.wizard import apply_setup


class TestStarterForms(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		# The rollback restores the database, not the cache.
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", "is_set_up", 0)
		delete_all_data()

	def set_up(self, camp_type: str = "Resident Camp") -> None:
		apply_setup({"camp_name": "Pine Lake Camp", "camp_type": camp_type, "payment_mode": "Free"})

	def get_forms(self, **filters) -> list:
		names = frappe.get_all("Cmp Question Set", filters=filters, order_by="title", pluck="name")
		return [frappe.get_doc("Cmp Question Set", name) for name in names]

	def get_titles(self, **filters) -> list[str]:
		return [form.title for form in self.get_forms(**filters)]

	def test_each_camp_type_gets_its_waivers_switched_off(self):
		both = ["Medical Consent", "Release Waiver"]
		for camp_type, titles in (
			("Resident Camp", both),
			("Day Camp", both),
			("Several Kinds", both),
			("Family Camp", ["Release Waiver"]),
			("Weekend Retreats", ["Retreat Waiver"]),
		):
			with self.subTest(camp_type):
				frappe.db.delete("Cmp Question Set")
				self.set_up(camp_type)
				self.assertEqual(self.get_titles(), sorted([*titles, *STAFF_FORMS]))
				self.assertEqual(self.get_titles(is_active=0, is_sample=1), self.get_titles())
				for form in self.get_forms(kind="Waiver"):
					who = "Every Staff Member" if form.title == STAFF_AGREEMENT else "Every Camper"
					self.assertEqual((form.needed_for, form.valid_for), (who, "Annual"))
					self.assertEqual(bool(form.with_health_form), form.title == "Medical Consent")
					self.assertGreater(len(strip_html(form.body)), 300)
				self.assertEqual(get_required_forms(), [])

	def test_the_questions_for_staff_stay_samples_until_the_camp_takes_them(self):
		self.set_up()
		application, reference = (self.get_forms(kind=kind)[0] for kind in ("Application", "Reference"))
		application.questions[0].label = "Where have you served?"
		application.save()
		self.assertEqual((application.is_sample, application.references_needed), (1, 2))
		# What the camp wrote would be lost, so it is told before.
		self.assertEqual(get_own_counts(), [{"label": "Form", "count": 1}])
		self.assertEqual(
			[row.label for row in reference.questions if row.depends_on_field], ["What is the reason?"]
		)
		for form in (application, reference):
			form.update({"is_active": 1}).save()
			self.assertFalse(form.is_sample)

	def test_a_camp_that_is_set_up_already_gets_the_forms_for_staff(self):
		"""And none of the waivers that it has deleted."""
		add_staff_forms()
		self.assertEqual(self.get_titles(), [])
		self.set_up()
		frappe.db.delete("Cmp Question Set")
		for _run in range(2):
			add_staff_forms()
			self.assertEqual(self.get_titles(), sorted(STAFF_FORMS))

	def test_a_form_of_the_same_name_stays_as_it_is(self):
		"""Also when the patch and a second setup come after it."""
		add_starter_forms()
		self.assertEqual(self.get_titles(), [])

		own = {"doctype": "Cmp Question Set", "title": "Release Waiver", "questions": [{"label": "Swims"}]}
		own = frappe.get_doc(own).insert()
		self.set_up()
		[consent] = self.get_forms(title="Medical Consent")
		consent.update({"body": "<p>The words of our lawyer.</p>", "is_active": 1}).save()
		before = [form.as_dict() for form in self.get_forms()]

		self.set_up()
		add_starter_forms()
		self.assertEqual([form.as_dict() for form in self.get_forms()], before)
		self.assertIn(own.name, [form.name for form in before])

	def test_the_camp_takes_a_sample_into_use_or_does_without(self):
		self.set_up()
		consent, waiver = self.get_forms(needed_for="Every Camper")
		waiver.update({"body": "<p>The words of our lawyer.</p>"}).save()
		samples = {"is_sample": 1, "title": ("not in", STAFF_FORMS)}
		self.assertEqual(self.get_titles(**samples), ["Medical Consent", "Release Waiver"])

		waiver.update({"is_active": 1}).save()
		self.assertEqual(self.get_titles(**samples), ["Medical Consent"])
		self.assertEqual([form.title for form in get_required_forms()], ["Release Waiver"])
		consent.update({"needed_for": "Not Required"}).save()
		self.assertEqual(self.get_titles(**samples), [])

	def test_delete_all_data_gives_them_back(self):
		self.set_up()
		self.assertEqual(get_own_counts(), [])
		[waiver] = self.get_forms(title="Release Waiver")
		waiver.update({"body": "<p>The words of our lawyer.</p>"}).save()
		self.assertEqual(get_own_counts(), [{"label": "Form", "count": 1}])

		delete_all_data()
		self.assertEqual(
			self.get_titles(is_sample=1, version=1),
			sorted(["Medical Consent", "Release Waiver", *STAFF_FORMS]),
		)
		self.assertEqual(get_own_counts(), [])
