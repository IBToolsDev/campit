# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One check of one person, with its result. What the results mean together is in campit/cmp_staff/clearance.py.

Track Changes is off, because a System Manager reads each Version row. So a comment on the check says who changed what
decides over the clearance, and only who can open the check reads it.
"""

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_years, cint, comma_and, escape_html, format_date, getdate, nowdate

from campit.photos import refuse_public_files

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True

REQUESTED, PENDING = "Requested", "Pending"
CLEARED, NOT_CLEARED, EXPIRED = "Cleared", "Not Cleared", "Expired"
RESULTS = (CLEARED, NOT_CLEARED, EXPIRED)

# What decides over the clearance.
WATCHED_FIELDS = ("person", "check_type", "status", "completed_on", "expires_on")


class CmpBackgroundCheck(Document):
	def validate(self):
		refuse_public_files(self, "report")
		self.refuse_lost_result()
		self.refuse_impossible_dates()
		if self.status in (REQUESTED, PENDING):
			self.requested_on = self.requested_on or nowdate()
		if self.status == CLEARED:
			self.fill_in_expiry()
			if self.expires_on and getdate(self.expires_on) < getdate():
				self.status = EXPIRED
		if self.has_value_changed("person") or self.has_value_changed("expires_on"):
			self.reminded_on = None

	def refuse_lost_result(self):
		"""A result stays one. Without it an earlier one would count again."""
		before = self.get_doc_before_save()
		if before and before.status in RESULTS and self.status not in RESULTS:
			frappe.throw(_("This check has a result already. Add a new check for a new request."))

	def refuse_impossible_dates(self):
		if self.status in RESULTS and not self.completed_on:
			frappe.throw(_("Enter the day of the result in Completed On."))
		if self.completed_on and getdate(self.completed_on) > getdate():
			frappe.throw(_("Completed On is in the future."))
		if self.completed_on and self.expires_on and getdate(self.expires_on) < getdate(self.completed_on):
			frappe.throw(_("Expires On cannot be before Completed On."))

	def fill_in_expiry(self):
		"""The check counts for the years of its type, unless the office typed another day. So a corrected Completed On
		or type moves the day that came from the old one, and the office hears when a day stays behind.
		"""
		before = self.get_doc_before_save()
		is_kept = before and before.expires_on and not self.has_value_changed("expires_on")
		by_type = self.get_expiry_of_type()
		if not self.expires_on or (is_kept and before.expires_on == before.get_expiry_of_type()):
			self.expires_on = by_type
			return
		is_corrected = self.has_value_changed("completed_on") or self.has_value_changed("check_type")
		if is_kept and is_corrected and before.expires_on != by_type:
			frappe.msgprint(
				_("Look at Expires On: it is still {0}. By the type {1} it would be {2}.").format(
					format_date(before.expires_on),
					frappe.bold(escape_html(self.check_type)),
					format_date(by_type) or _("empty"),
				),
				indicator="orange",
			)

	def get_expiry_of_type(self) -> date | None:
		"""The last day on which the check counts by its type, or None when the type never ends."""
		years = cint(frappe.db.get_value("Cmp Background Check Type", self.check_type, "valid_for_years"))
		return getdate(add_years(self.completed_on, years)) if years and self.completed_on else None

	def on_update(self):
		self.note_changes()

	def note_changes(self):
		"""Say in a comment who changed what decides over the clearance. The other fields are never in it."""
		before = self.get_doc_before_save()
		if not before:
			return
		values = [(field, before.describe(field), self.describe(field)) for field in WATCHED_FIELDS]
		changes = [
			_("{0} from {1} to {2}").format(self.meta.get_translated_label(field), old, new)
			for field, old, new in values
			if old != new
		]
		if changes:
			# The timeline puts the name of the user in front.
			self.add_comment("Info", _("changed {0}").format(comma_and(changes, add_quotes=False)))

	def describe(self, field: str) -> str:
		if not self.get(field):
			return _("nothing")
		if field == "person":
			return escape_html(f"{self.person_name} ({self.person})")
		return escape_html(self.get_formatted(field))
