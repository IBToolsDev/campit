# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr

from campit.cmp_camp.questions import (
	CHOICE_TYPES,
	CONDITION_TYPES,
	NO,
	YES,
	get_choices,
	get_fieldname,
)


class CmpQuestionSet(Document):
	"""A form and its questions; `campit.cmp_camp.questions` asks them."""

	def validate(self):
		self.name_the_answers()
		for row in self.questions:
			if row.question_type in CHOICE_TYPES and not get_choices(row.options):
				frappe.throw(_("Row {0}: list the choices, one on each line.").format(row.idx))
			if self.kind == "Inquiry" and row.question_type == "Attach":
				frappe.throw(_("Row {0}: a guest cannot add a file to an inquiry.").format(row.idx))
			self.check_condition(row)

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
