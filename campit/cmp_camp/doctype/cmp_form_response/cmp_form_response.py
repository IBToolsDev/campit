# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

from campit import inquiries
from campit.cmp_camp.questions import attach_files, check_answers
from campit.cmp_camp.seats import retry_when_busy


class CmpFormResponse(Document):
	"""One filled form. Its answers are checked once, when it is made, so a later change to the form leaves
	them readable."""

	def validate(self):
		self.full_name = " ".join(part for part in (self.first_name, self.last_name) if part)
		if not self.is_new():
			return
		if not frappe.db.get_value("Cmp Question Set", self.question_set, "is_active"):
			frappe.throw(_("This form is not in use."))
		self.set(
			"answers", check_answers(self.question_set, {row.question: row.answer for row in self.answers})
		)

	def after_insert(self):
		attach_files(self, self.question_set)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	def make_reservation(self, event: str, spots_held: int) -> str:
		"""Make a Requested group reservation of this inquiry, and return its name. A second tap finds the first."""
		response = frappe.get_doc(self.doctype, self.name, for_update=True)
		response.check_permission("write")
		reservation = response.group_reservation or inquiries.make_reservation(response, event, spots_held)
		# The browser gets this document back.
		self.reload()
		return reservation
