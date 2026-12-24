# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a waiver holds beside its questions, and the version of its text."""

import frappe
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.test_questions import make_form

TEXT = "<p>Ben may take part in all activities.</p>"


def make_waiver(**values) -> Document:
	"""A new waiver that every camper needs, without questions."""
	return make_form(
		**{
			"title": "Test Waiver",
			"questions": [],
			"kind": "Waiver",
			"body": TEXT,
			"needed_for": "Every Camper",
			**values,
		}
	)


class TestQuestionSet(IntegrationTestCase):
	def test_a_waiver_needs_a_text_and_a_form_needs_a_question(self):
		make_waiver()
		for values in ({"kind": "Waiver", "body": "<p> <br></p>"}, {"kind": "Form"}):
			with self.subTest(values):
				self.assertRaises(frappe.ValidationError, make_waiver, **values)

	def test_only_a_change_of_the_text_raises_the_version(self):
		waiver = make_waiver(version=7)
		self.assertEqual(waiver.version, 1)
		waiver.update({"title": "Another Title", "version": 9}).save()
		self.assertEqual(waiver.version, 1)
		waiver.update({"body": f"{TEXT}<p>Also at night.</p>"}).save()
		self.assertEqual(waiver.version, 2)
		self.assertEqual(frappe.copy_doc(waiver).insert().version, 1)

	def test_a_kind_keeps_only_what_fits_it(self):
		form = make_form(kind="Form", body=TEXT, with_health_form=1, needed_for="Every Camper")
		self.assertEqual(
			(form.body, form.requires_signature, form.with_health_form, form.needed_for),
			(None, 0, 0, "Every Camper"),
		)
		self.assertEqual(make_form(kind="Application", needed_for="Every Camper").needed_for, "Not Required")
		session = make_open_session()
		waiver = make_waiver(event=session.name, session_type="Weekend")
		self.assertIsNone(waiver.session_type)

	def test_the_session_types_are_those_of_a_camp_week(self):
		types = {
			doctype: frappe.get_meta(doctype).get_field("session_type").options
			for doctype in ("Cmp Question Set", "Cmp Session")
		}
		self.assertEqual(types["Cmp Question Set"], types["Cmp Session"])
