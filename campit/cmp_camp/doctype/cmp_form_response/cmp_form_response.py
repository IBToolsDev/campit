# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, cstr, getdate

from campit import inquiries
from campit.cmp_camp import hiring
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import ONCE, REFERENCE
from campit.cmp_camp.hiring import REQUESTED
from campit.cmp_camp.history import PrivateHistory
from campit.cmp_camp.questions import attach_files, check_answers
from campit.cmp_camp.required_forms import NEEDS_CORRECTION
from campit.cmp_camp.seats import retry_when_busy
from campit.sealed import sealed_request

# Frappe's list of linked records would count an application for everyone who can open the person.
exclude_from_linked_with = True

# What proves who filled in or signed the form, or applied. Only campit/form_page.py, required_forms.py,
# staff_applications.py and references.py write it, with `flags.set_by_code`. Anyone else who adds a response gets
# none of it, so the response counts for nobody.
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
	"stage",
	"application",
	"relationship",
	"key_hash",
	"requested_on",
	"reminded_on",
)
PAPER_FIELDS = ("received_on", "paper_scan")
# A reference is stored before the referee answers. These change until then, and only by code. Set Only Once lets
# nobody change a field, so it cannot guard them.
FIELDS_OF_A_REQUEST = ("email", "answers", "key_hash", "requested_on", "reminded_on")
# From here on a failed move of an application can be undone.
SAVEPOINT = "campit_stage"


class CmpFormResponse(PrivateHistory):
	"""One filled form. A stored one never changes, because it may be a signature: its fields are Set Only Once,
	except the status, the note to the family, what belongs to a form on paper, the stage of an application and a
	reference that nobody has answered yet."""

	def onload(self):
		if not self.stage:
			return
		self.set_onload("referees", hiring.get_referees(self.name))
		if hiring.can_read_warnings():
			self.set_onload("warnings", hiring.get_warnings(self))

	def validate(self):
		if self.is_new():
			self.fill_in()
		else:
			self.check_changes(self.get_doc_before_save())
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
			if self.status == REQUESTED:
				self.status = "New"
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
		if self.status == REQUESTED:
			self.answers = []
		elif not self.received_on_paper:
			self.check_answers()

	def check_answers(self):
		answers = {row.question: row.answer for row in self.answers}
		self.set("answers", check_answers(self.question_set, answers))

	def check_changes(self, before: Document):
		"""Refuse a change that Set Only Once cannot see, and check the answer of a referee when it comes."""
		is_answer = before.status == REQUESTED and self.status != REQUESTED
		if not (before.status == REQUESTED and self.flags.set_by_code):
			self.refuse_other_values(before)
			if is_answer or (self.status == REQUESTED and before.status != REQUESTED):
				frappe.throw(
					_("Only the answer of the referee changes the status Requested."),
					frappe.CannotChangeConstantError,
				)
		elif is_answer:
			self.check_answers()
		if self.stage != before.stage:
			hiring.check_stage(self, before.stage)
			frappe.db.savepoint(SAVEPOINT)

	def refuse_other_values(self, before: Document):
		for field in FIELDS_OF_A_REQUEST:
			if field == "answers":
				is_same = self.is_child_table_same(field)
			else:
				# Frappe takes an empty date for today.
				is_same = bool(self.get(field)) == bool(before.get(field)) and not self.has_value_changed(
					field
				)
			if not is_same:
				frappe.throw(
					_("{0} cannot change any more.").format(self.meta.get_translated_label(field)),
					frappe.CannotChangeConstantError,
				)

	def after_insert(self):
		attach_files(self, self.question_set)

	def on_update(self):
		before = self.get_doc_before_save()
		if not before or self.stage == before.stage:
			return
		try:
			hiring.follow_stage(self, before.stage)
		except Exception:
			# Moving several cards at once goes on after an error. The stage never says something else than the access.
			frappe.db.rollback(save_point=SAVEPOINT)
			raise

	def on_trash(self):
		"""What the referees wrote goes with the application. Nobody may keep a copy in Deleted Document."""
		for reference in frappe.get_all(self.doctype, filters={"application": self.name}, pluck="name"):
			frappe.delete_doc(self.doctype, reference, ignore_permissions=True, delete_permanently=True)

	def after_delete(self):
		hiring.follow_deletion(self)

	def save_by_code(self, **values) -> None:
		"""Change what only code changes. The caller has locked this response and checked the right.

		A Version row would show the answers of a referee to people who may not read them.
		"""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True, ignore_version=self.kind == REFERENCE)
		finally:
			self.flags.set_by_code = False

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
