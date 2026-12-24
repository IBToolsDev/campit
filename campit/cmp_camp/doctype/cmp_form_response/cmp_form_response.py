# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, cstr, getdate

from campit import inquiries
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import ONCE
from campit.cmp_camp.questions import attach_files, check_answers
from campit.cmp_camp.required_forms import NEEDS_CORRECTION
from campit.cmp_camp.seats import retry_when_busy
from campit.sealed import sealed_request

# What proves who filled in or signed the form. Only campit/form_page.py and required_forms.py write it, with
# `flags.set_by_code`. Anyone else who adds a response gets none of it, so the response counts for nobody.
PROOF_FIELDS = (
	"subject",
	"registration",
	"person",
	"signer_name",
	"agreed",
	"signed_on",
	"signed_ip",
	"agreement_version",
	"agreement_text",
	"valid_until",
	"received_on_paper",
	"received_by",
	"send_key",
)
PAPER_FIELDS = ("received_on", "paper_scan")


class CmpFormResponse(Document):
	"""One filled form. A stored one never changes, because it may be a signature: its fields are Set Only Once,
	except the status, the note to the family and what belongs to a form on paper."""

	def validate(self):
		if self.is_new():
			self.fill_in()
		if not self.received_on_paper:
			self.update(dict.fromkeys(PAPER_FIELDS))
		elif self.received_on and self.has_value_changed("received_on"):
			self.check_received_on()
		if self.paper_scan and not self.paper_scan.startswith("/private/files/"):
			frappe.throw(
				_("This scan is public. Add it again as a private file, so that only the camp sees it.")
			)
		if self.status == NEEDS_CORRECTION and not cstr(self.correction_note).strip():
			frappe.throw(_("Write what the family should correct."))

	def check_received_on(self):
		"""A paper from more than a year before the camp week is the one of last season, or the year is wrong. One that
		came these days counts all the same, as in the camp app, and so does any for a form that is signed once.
		"""
		day = getdate(self.received_on)
		if day > getdate():
			frappe.throw(_("Received On is in the future."))
		valid_for = frappe.db.get_value("Cmp Question Set", self.question_set, "valid_for")
		first_day = getdate(frappe.db.get_value("Cmp Session", self.event, "start_date"))
		if valid_for != ONCE and day < min(add_years(first_day, -1), add_days(getdate(), -90)):
			frappe.throw(_("Received On is more than a year before the camp week. Please check the year."))

	def fill_in(self):
		"""Check the answers once, so that a later change to the form leaves them readable."""
		if not self.flags.set_by_code:
			self.update(dict.fromkeys(PROOF_FIELDS))
		self.kind, is_active = frappe.db.get_value(
			"Cmp Question Set", self.question_set, ["kind", "is_active"]
		)
		if not is_active:
			frappe.throw(_("This form is not in use."))
		self.full_name = (
			frappe.db.get_value("Cmp Person", self.subject, "full_name")
			if self.subject
			else " ".join(part for part in (self.first_name, self.last_name) if part)
		)
		if not self.received_on_paper:
			answers = {row.question: row.answer for row in self.answers}
			self.set("answers", check_answers(self.question_set, answers))

	def after_insert(self):
		attach_files(self, self.question_set)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def make_reservation(self, event: str, spots_held: int) -> str:
		"""Make a Requested group reservation of this inquiry, and return its name. A second tap finds the first."""
		response = frappe.get_doc(self.doctype, self.name, for_update=True)
		response.check_permission("write")
		reservation = response.group_reservation or inquiries.make_reservation(response, event, spots_held)
		# The browser gets this document back.
		self.reload()
		return reservation
