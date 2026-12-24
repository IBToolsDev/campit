# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import refresh_titles


class CmpOrganization(Document):
	def before_insert(self):
		# A second import of one file must not add each church again.
		if frappe.flags.in_import and frappe.db.exists(
			"Cmp Organization", {"organization_name": self.organization_name}
		):
			frappe.throw(
				_("{0} is in Campit already. Take this row out of the file.").format(
					frappe.bold(escape_html(self.organization_name))
				)
			)

	def on_update(self):
		if self.get_doc_before_save() and self.has_value_changed("organization_name"):
			refresh_titles(organization=self.name)
