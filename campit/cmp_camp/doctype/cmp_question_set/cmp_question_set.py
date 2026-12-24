# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, strip_html

from campit.cmp_camp.questions import (
	CHOICE_TYPES,
	CONDITION_TYPES,
	NO,
	YES,
	get_choices,
	get_fieldname,
)

WAIVER, APPLICATION, REFERENCE = "Waiver", "Application", "Reference"
# The kinds that a camper or staff member can need before camp.
NEEDED_KINDS = ("Form", WAIVER)
# The kinds that people without an account answer.
GUEST_KINDS = ("Inquiry", REFERENCE)
NOT_REQUIRED, EVERY_CAMPER, EVERY_STAFF_MEMBER = "Not Required", "Every Camper", "Every Staff Member"
ANNUAL, PER_SESSION, ONCE = "Annual", "Per Session", "Once"
MOST_REFERENCES = 5


class CmpQuestionSet(Document):
	"""A form: its questions, the text that a family signs, and who needs it. `campit.cmp_camp.questions` asks
	the questions, and `campit.cmp_camp.required_forms` knows who has not filled it in yet."""

	def validate(self):
		self.check_content()
		self.clear_what_does_not_fit()
		self.count_versions()
		self.name_the_answers()
		for row in self.questions:
			if row.question_type in CHOICE_TYPES and not get_choices(row.options):
				frappe.throw(_("Row {0}: list the choices, one on each line.").format(row.idx))
			if self.kind in GUEST_KINDS and row.question_type == "Attach":
				frappe.throw(
					_(
						"Row {0}: people answer this form without an account, so they cannot add a file."
					).format(row.idx)
				)
			self.check_condition(row)

	def check_content(self):
		if self.kind == WAIVER:
			if not strip_html(cstr(self.body)).strip():
				frappe.throw(_("Write the Text to Sign."))
		elif not self.questions:
			frappe.throw(_("Add a question."))
		if cint(self.references_needed) > MOST_REFERENCES:
			frappe.throw(_("References Needed can be {0} at most.").format(MOST_REFERENCES))

	def clear_what_does_not_fit(self):
		"""Empty the fields that the form of this kind does not show."""
		if self.kind != WAIVER:
			self.update({"body": None, "requires_signature": 0, "with_health_form": 0})
		if self.kind not in NEEDED_KINDS:
			self.needed_for = NOT_REQUIRED
		if self.kind != APPLICATION:
			self.references_needed = 0
		if self.event:
			self.session_type = None
		# The camp took the text into use, or does not need it. Nobody needs a form of the other kinds before camp.
		if self.is_active or (self.kind in NEEDED_KINDS and self.needed_for == NOT_REQUIRED):
			self.is_sample = 0

	def count_versions(self):
		"""Raise the version when the text changes, or the questions of a form without a text. Only this sets it."""
		before = self.get_doc_before_save()
		if not before:
			self.version = 1
			return
		is_same = self.body == before.body
		if self.kind != WAIVER:
			is_same = self.is_child_table_same("questions")
		self.version = before.version + (not is_same)

	def name_the_answers(self):
		"""Give each question its own answer name. A typed name stays, and a blank one is made from the label."""
		taken = set()
		for row in self.questions:
			row.fieldname = get_fieldname(row.fieldname)
			if row.fieldname in taken:
				frappe.throw(_("Row {0}: another question has this Answer Name.").format(row.idx))
			if row.fieldname:
				taken.add(row.fieldname)
		for row in self.questions:
			if row.fieldname:
				continue
			base = get_fieldname(row.label) or "question"
			name, number = base, 1
			while name in taken:
				number += 1
				name = f"{base}_{number}"
			row.fieldname = name
			taken.add(name)

	def check_condition(self, row):
		"""Keep the condition of *row* as the answer name and the answer that shows it."""
		typed = cstr(row.depends_on_field).strip()
		if not typed:
			row.depends_on_value = None
			return

		source = self.get_earlier_question(row, typed)
		if source.question_type not in CONDITION_TYPES or source.depends_on_field:
			frappe.throw(
				_("Row {0}: choose a Select, Multi Select or Check question that is always asked.").format(
					row.idx
				)
			)
		value = cstr(row.depends_on_value).strip()
		is_tick = source.question_type == "Check"
		choices = [YES, NO] if is_tick else get_choices(source.options)
		if is_tick:
			value = value.capitalize()
		if value not in choices:
			frappe.throw(
				_("Row {0}: With the Answer must be one of: {1}.").format(row.idx, ", ".join(choices))
			)
		row.depends_on_field, row.depends_on_value = source.fieldname, value

	def get_earlier_question(self, row, typed: str):
		"""The question above *row* whose answer name is *typed*, or else the one with that label."""
		earlier = self.questions[: row.idx - 1]
		found = [question for question in earlier if question.fieldname == typed] or [
			question for question in earlier if question.label.strip().casefold() == typed.casefold()
		]
		if len(found) != 1:
			frappe.throw(
				_("Row {0}: type one earlier question, or its Answer Name when two read the same.").format(
					row.idx
				)
			)
		return found[0]


def get_missing_kinds() -> list[str]:
	"""The kinds of form without which nobody can apply, and of which none is in use."""
	application = get_active_form(APPLICATION)
	kinds = [] if application else [APPLICATION]
	if (not application or application.references_needed) and not get_active_form(REFERENCE):
		kinds.append(REFERENCE)
	return kinds


def get_active_form(kind: str) -> Document | None:
	"""The oldest form of *kind* that is in use."""
	filters = {"kind": kind, "is_active": 1}
	name = frappe.db.get_value("Cmp Question Set", filters, order_by="creation asc, name asc")
	return name and frappe.get_cached_doc("Cmp Question Set", name)
