# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The history of a form with fields that not everyone who opens it may read.

Frappe sends the last changes of a form to everyone who may read it, with the old and the new value of every
field, also of those that it keeps from them on the form (`frappe.desk.form.load.get_versions`). No screen shows
these, but the browser has them.
"""

from copy import copy
from functools import cached_property

import frappe
from frappe.model.document import Document
from frappe.utils import cint

# What a family pays, and why an amount was changed. Who reads that gets the history, so nothing of a higher level
# is in it, such as which forms are missing.
PRIVATE_LEVEL = 1


class PrivateHistory(Document):
	"""A document that sends its history only to who may read its fields of PRIVATE_LEVEL, if it has any.

	Frappe asks the meta of the document whether there is a history to send.
	"""

	@cached_property
	def meta(self):
		meta = frappe.get_meta(self.doctype)
		has_private_fields = any(cint(field.permlevel) == PRIVATE_LEVEL for field in meta.fields)
		if not has_private_fields or PRIVATE_LEVEL in meta.get_permlevel_access("read"):
			return meta
		meta = copy(meta)
		meta.track_changes = 0
		return meta

	def save_version(self):
		"""Keep a change also of someone who does not get the history, such as a parent in the web app."""
		own_meta, self.meta = self.meta, copy(frappe.get_meta(self.doctype))
		self.meta.fields = [field for field in self.meta.fields if cint(field.permlevel) <= PRIVATE_LEVEL]
		try:
			super().save_version()
		finally:
			self.meta = own_meta
