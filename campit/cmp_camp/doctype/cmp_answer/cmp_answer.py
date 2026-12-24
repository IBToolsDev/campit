# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document


class CmpAnswer(Document):
	def validate(self):
		"""Frappe calls this only when someone saves the row alone, past the form that would refuse a change."""
		frappe.throw(_("An answer can only be saved together with its form."))
