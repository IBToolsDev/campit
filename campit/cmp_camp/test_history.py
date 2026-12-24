# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets the history of a form, and that every change is in it."""

import json
from unittest.mock import patch

import frappe
from frappe.desk.form.load import get_docinfo, getdoc
from frappe.model.document import get_controller

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.history import PrivateHistory
from campit.home import CANCEL_REASONS, cancel_registration
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_user
from campit.tests.shipped import get_doctypes

NOTE = "Okapinote"
WRITTEN = ("notes", "override_reason", "roommate_request")


class TestPrivateHistory(MoneyTestCase):
	def get_history(self, user: str, doctype: str, name: str) -> list[str]:
		"""The history that comes to the browser of *user* with the form, and when only its side is read again."""
		found = []
		with self.set_user(user):
			for load in (getdoc, get_docinfo):
				frappe.local.response = frappe._dict(docs=[])
				load(doctype=doctype, name=name)
				found.append(frappe.as_json(frappe.local.response.docinfo.versions))
		return found

	def test_only_who_reads_money_gets_the_history_of_a_registration(self):
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		registration = self.register(self.make_week(300))
		answer = {"question": "why", "label": "Why camp?", "answer": NOTE}
		# Frappe keeps no history in a test, unless the test asks for it.
		with patch.object(frappe, "in_test", False):
			registration.reload().update({**dict.fromkeys(WRITTEN, NOTE), "answers": [answer]})
			registration.save()
			registration.adjust(-17, "Father in prison")
			with self.set_user(self.user):
				cancel_registration(registration.name, CANCEL_REASONS[1])
		# Camp Finance gets it too, so it holds no reason of the family, no form, no answer and no note.
		words = ("Father in prison", "cancelled_on")
		history = json.dumps(frappe.get_all("Version", {"docname": registration.name}, pluck="data"))
		hidden_words = (CANCEL_REASONS[1], "cancel_reason", "forms_status", "missing_items", NOTE, *WRITTEN)
		for hidden in hidden_words:
			self.assertNotIn(hidden, history)
		for profile, is_shown in (("Camp Nurse", False), ("Camp Office", True), ("Camp Treasurer", True)):
			user = make_user(profile)
			for history in self.get_history(user, registration.doctype, registration.name):
				with self.subTest(profile):
					self.assertEqual([word in history for word in words], [is_shown] * 2)

	def test_a_form_without_money_sends_its_history_but_no_key(self):
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		waiver = make_waiver()
		answer = {"doctype": "Cmp Form Response", "question_set": waiver.name, "subject": self.anna.name}
		answer = frappe.get_doc(answer).insert().reload()
		answer.update({"status": "Processed", "key_hash": NOTE})
		with patch.object(frappe, "in_test", False), patch.object(type(answer), "validate"):
			answer.save()
		for history in self.get_history(make_user("Camp Office"), answer.doctype, answer.name):
			self.assertIn("Processed", history)
			self.assertNotIn(NOTE, history)

	def test_each_form_with_private_fields_keeps_its_history_private(self):
		for name, data in get_doctypes().items():
			if data.get("track_changes") and any(field.get("permlevel") for field in data["fields"]):
				with self.subTest(name):
					self.assertTrue(issubclass(get_controller(name), PrivateHistory))
