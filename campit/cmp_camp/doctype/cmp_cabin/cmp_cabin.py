# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A cabin, a group, a tent or a room in which campers or staff sleep. campit/cmp_camp/cabins.py says who sleeps in it."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from campit.cmp_camp.seats import CONFIRMED, PENDING
from campit.cmp_staff.duty import get_running_weeks


class CmpCabin(Document):
	def validate(self):
		self.refuse_backward_pairs()
		if not self.is_new() and self.has_value_changed("is_active") and not self.is_active:
			self.refuse_while_in_use()

	def refuse_backward_pairs(self):
		if 0 < cint(self.max_age) < cint(self.min_age):
			frappe.throw(_("The Youngest Age cannot be above the Oldest Age."))
		grades = self.meta.get_field("min_grade").options.split("\n")
		if self.min_grade and self.max_grade and grades.index(self.min_grade) > grades.index(self.max_grade):
			frappe.throw(_("The Lowest Grade cannot be above the Highest Grade."))

	def refuse_while_in_use(self):
		"""Nobody switches off the cabin in which someone sleeps now."""
		used = {
			"cabin": self.name,
			"event": ("in", [week.name for week in get_running_weeks()]),
			"status": ("in", (CONFIRMED, PENDING)),
		}
		if frappe.db.exists("Cmp Registration", used):
			frappe.throw(_("People of a camp week that is running sleep in {0}.").format(self.name))
