# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from campit.cmp_camp.doctype.cmp_group_reservation import cmp_group_reservation
from campit.cmp_money.account import allocate, lock_account
from campit.cmp_money.doctype.cmp_payment import cmp_payment
from campit.payment_mode import is_paid


class CmpOrganization(Document):
	def onload(self):
		# Imported late, because it imports orders, which imports this module's neighbours.
		from campit.cmp_money import office_actions

		office_actions.add_account_onload(self, self.doctype, self.name)

	def before_insert(self):
		# A second import of one file must not add each church again.
		if frappe.flags.in_import and frappe.db.exists(
			"Cmp Organization", {"organization_name": self.organization_name}
		):
			frappe.throw(
				_("{0} is in CampIT already. Take this row out of the file.").format(
					frappe.bold(escape_html(self.organization_name))
				)
			)

	def on_update(self):
		if self.get_doc_before_save() and self.has_value_changed("organization_name"):
			cmp_group_reservation.refresh_titles(organization=self.name)
			cmp_payment.refresh_titles(self.doctype, self.name)

	def before_rename(self, old: str, new: str, merge: bool = False):
		if merge and is_paid():
			lock_account(self.doctype, new)

	def after_rename(self, old: str, new: str, merge: bool = False):
		if merge and is_paid():
			# Frappe has given it the registrations and the payments of *old*.
			cmp_payment.refresh_titles(self.doctype, new)
			allocate(self.doctype, new)
