# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A Web Form on the site saves only its own doctype, although Payments replaces Frappe's save."""

import json
from unittest.mock import patch

import frappe
from frappe.handler import execute_cmd
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request

ACCEPT = "frappe.website.doctype.web_form.web_form.accept"
# The address of Payments' copy, which guests can call too.
COPY = "payments.overrides.payment_webform.accept"


class TestWebForm(IntegrationTestCase):
	def tearDown(self):
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		super().tearDown()

	def test_frappes_own_save_is_back(self):
		for method in (ACCEPT, COPY):
			self.assertEqual(frappe.override_whitelisted_method(method), ACCEPT)

	def test_a_guest_cannot_choose_the_doctype(self):
		form = frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "Ask the Camp",
				"route": "ask-the-camp",
				"doc_type": "ToDo",
				"module": "Cmp Camp",
				"published": 1,
				"web_form_fields": [{"fieldname": "description", "fieldtype": "Text", "label": "Question"}],
			}
		).insert()
		before = frappe.db.count("Cmp Person")

		data = {"doctype": "Cmp Person", "first_name": "Eve", "description": "When does camp start?"}
		sent = frappe._dict(web_form=form.name, data=json.dumps(data))
		for method in (ACCEPT, COPY):
			set_request(method="POST", path="/")
			with (
				self.subTest(method),
				self.set_user("Guest"),
				patch.object(frappe.local, "form_dict", sent.copy()),
				patch.object(frappe.local, "request_ip", "127.0.0.1", create=True),
			):
				saved = execute_cmd(method)
				self.assertEqual((saved.doctype, saved.description), ("ToDo", "When does camp start?"))
		self.assertEqual(frappe.db.count("Cmp Person"), before)
