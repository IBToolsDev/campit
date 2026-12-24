# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Photos and other files of people, which stay private: anyone on the internet can open a public file."""

import frappe
from frappe import _
from frappe.model.document import Document


def refuse_public_photo(doc: Document) -> None:
	"""Refuse *doc* when its photo is a public file or a picture on another website."""
	if doc.photo and not doc.photo.startswith("/private/files/"):
		frappe.throw(
			_("This photo is public. Add it again as a private file, so that only the camp sees it.")
		)


def refuse_public_upload(file: Document, method: str | None = None) -> None:
	"""Refuse a public file of a person or a household while it is uploaded. After that it would stay public."""
	if file.attached_to_doctype in ("Cmp Person", "Cmp Household") and file.file_url.startswith("/files/"):
		frappe.throw(
			_("A public file can be opened by anyone on the internet. Add it again as a private file.")
		)
