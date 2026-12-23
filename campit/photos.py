# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Photos of people, which stay private: anyone on the internet can open a public file."""

import frappe
from frappe import _
from frappe.model.document import Document


def refuse_public_photo(doc: Document) -> None:
	"""Refuse *doc* when its photo is a public file or a picture on another website."""
	if doc.photo and not doc.photo.startswith("/private/files/"):
		frappe.throw(
			_("This photo is public. Add it again as a private file, so that only the camp sees it.")
		)
