# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from campit.cmp_camp.derived import is_adult
from campit.cmp_health.campers import get_past_moment, get_place

OPEN, CLOSED = "Open", "Closed"
# After these the camper is not at camp any more, and the camp must show that a parent knew.
LEAVES_CAMP = ("Sent Home", "Sent to Doctor or Hospital")

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpHealthVisit(Document):
	"""One visit to the health center. It is open until it has an outcome, and then it stays as it is."""

	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status == CLOSED:
			frappe.throw(_("This visit is closed. Write what comes later as a comment."))
		if before and before.person != self.person:
			frappe.throw(_("A visit belongs to one person. Add a new visit for someone else."))
		self.visit_on = get_past_moment(self.visit_on)
		if not before:
			self.seen_by = frappe.session.user
			self.registration, self.event = get_place(self.person, self.visit_on)
		self.check_call()
		self.status = CLOSED if self.outcome else OPEN

	def on_trash(self):
		# Delete Health Records. No request of a browser can say this.
		if not self.flags.ignore_permissions:
			frappe.throw(_("A visit is never deleted."), frappe.PermissionError)

	def check_call(self) -> None:
		if self.parent_contacted and not self.parent_contacted_on:
			self.parent_contacted_on = now_datetime()
		elif not self.parent_contacted:
			self.parent_contacted_on = None
		if (
			self.outcome in LEAVES_CAMP
			and not (self.parent_contact_notes or "").strip()
			and not is_adult(*frappe.db.get_value("Cmp Person", self.person, ["life_stage", "birth_date"]))
		):
			frappe.throw(_("Write down what you told the parent, or that nobody answered."))
