# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The health form as it is stored: what an answer means, and what only the review may set."""

import frappe
from frappe.model import no_value_fields
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import (
	DOCUMENTS,
	FAMILY_FIELDS,
	NOT_REVIEWED,
	REVIEW_FIELDS,
	WARNINGS,
)
from campit.tests.people import make_person, make_user

ALLERGY = {"has_allergies": "Yes", "food_allergies": "Peanuts", "allergy_severity": "Severe"}


def make_profile(person: str, **values) -> Document:
	"""A health form with *values*, as the office types it in. For what the review sets, use `review`."""
	return frappe.get_doc({"doctype": "Cmp Health Profile", "person": person, **values}).insert()


def make_medication(person: str, **values) -> Document:
	medication = {"doctype": "Cmp Medication", "person": person, "medication_name": "Cetirizine"}
	doc = frappe.get_doc({**medication, "dose": "1 tablet", "at_dinner": 1, **values})
	# With a registration it is the copy of the camp, which only code makes.
	doc.flags.set_by_code = bool(doc.registration)
	return doc.insert()


class TestHealthProfile(IntegrationTestCase):
	def setUp(self):
		self.child = make_person("Anna", 10)

	def test_every_field_belongs_to_the_family_or_to_the_nurse(self):
		"""A new field must not reach the web app, or be open to it, before someone has decided that."""
		known = {
			*FAMILY_FIELDS,
			*DOCUMENTS,
			*REVIEW_FIELDS,
			"person",
			"person_name",
			"confirmed_by_family_on",
		}
		fields = frappe.get_meta("Cmp Health Profile").fields
		stored = {field.fieldname for field in fields if field.fieldtype not in no_value_fields}
		self.assertEqual(stored, known)
		self.assertLessEqual(set(WARNINGS), set(FAMILY_FIELDS))

	def test_a_no_empties_what_stands_behind_it(self):
		profile = make_profile(self.child.name, **ALLERGY, has_special_diet="Yes", diet="Vegetarian")
		profile.update({"has_allergies": "No", "has_special_diet": "No"}).save()
		profile.reload()
		for field in ("allergies", "food_allergies", "allergy_severity", "needs_epinephrine", "diet"):
			self.assertIsNone(profile.get(field), field)

	def test_details_without_an_answer_are_a_yes(self):
		profile = make_profile(self.child.name, food_allergies="Peanuts")
		self.assertEqual(profile.has_allergies, "Yes")
		self.assertIsNone(profile.has_conditions)

	def test_the_form_changes_nothing_that_the_review_sets(self):
		sent = {
			"review_status": "Reviewed",
			"reviewed_by": "Administrator",
			"staff_note": "Fine",
			"reviewed_facts": "{}",
		}
		with self.set_user(make_user("Camp Nurse")):
			profile = make_profile(self.child.name, **sent)
			self.assertEqual(profile.review_status, NOT_REVIEWED)
			profile.update(sent).save()
		profile.reload()
		self.assertEqual([profile.get(field) for field in sent], [NOT_REVIEWED, None, None, None])

	def test_one_person_has_one_health_form(self):
		make_profile(self.child.name)
		self.assertRaises(frappe.UniqueValidationError, make_profile, self.child.name)

	def test_a_form_is_not_finished_tomorrow(self):
		with self.assertRaisesRegex(frappe.ValidationError, "in the future"):
			make_profile(self.child.name, confirmed_by_family_on=add_days(nowdate(), 1))

	def test_a_document_is_never_public(self):
		for address in ("/files/card.jpg", "https://example.com/card.jpg"):
			with self.subTest(address), self.assertRaisesRegex(frappe.ValidationError, "public"):
				make_profile(self.child.name, insurance_card=address)
