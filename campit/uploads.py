# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The photos and PDFs that a family adds to a form. Each is a private file."""

from io import BytesIO
from pathlib import Path

import frappe
from frappe import _
from frappe.core.api.file import get_max_file_size
from frappe.model.document import Document
from frappe.utils.pdf import pdf_contains_js
from pypdf.errors import PyPdfError

from campit.cmp_camp.household import get_own_person
from campit.photos import get_small_photo
from campit.sealed import sealed_request

# The longest side of a photo of a paper, in pixels, so that the small print stays readable.
LONGEST_SIDE = 1600
PHOTO_STARTS = (b"\xff\xd8", b"\x89PNG")
PDF_START = b"%PDF-"
MEGABYTE = 1024 * 1024


@frappe.whitelist(methods=["POST"])
@sealed_request
def add_file() -> dict[str, str]:
	"""Keep the uploaded file as a coming answer of the signed-in user. Its address is the answer.

	`questions.check_answers` takes the file only from the same user, and the response then owns it.
	"""
	get_own_person()
	upload = frappe.request.files.get("file")
	if not upload:
		frappe.throw(_("Choose a file."))
	return {"file_url": save_upload(upload.stream.read(), upload.filename).file_url}


def save_upload(
	content: bytes, name: str | None, attached_to: Document | None = None, fieldname: str | None = None
) -> Document:
	"""The File with *content*: a PDF as it came, or a photo as a small JPEG without the place where it was taken.

	It belongs to the record *attached_to*, and to its field *fieldname*. The caller has checked the user.
	"""
	stem = Path(name or "").stem or "file"
	if content.startswith(PHOTO_STARTS):
		content, name = get_small_photo(content, LONGEST_SIDE), f"{stem}.jpg"
	elif content.startswith(PDF_START):
		check_pdf(content)
		name = f"{stem}.pdf"
	else:
		frappe.throw(_("Choose a photo (JPG or PNG) or a PDF file."))
	file = {
		"doctype": "File",
		"file_name": name,
		"content": content,
		"is_private": 1,
		"attached_to_doctype": attached_to and attached_to.doctype,
		"attached_to_name": attached_to and attached_to.name,
		"attached_to_field": fieldname,
	}
	return frappe.get_doc(file).insert(ignore_permissions=True)


def check_pdf(content: bytes) -> None:
	"""Refuse a PDF that Frappe would refuse in words of its own, or that breaks its reader."""
	most = get_max_file_size()
	if len(content) > most:
		frappe.throw(_("This PDF is larger than {0} MB. Add a photo of the page.").format(most // MEGABYTE))
	try:
		has_program = pdf_contains_js(content)
	except (PyPdfError, ValueError, KeyError, RecursionError):
		frappe.throw(_("This PDF cannot be read. Add a photo of the page."))
	if has_program:
		frappe.throw(_("This PDF has a program in it. Add a photo of the page."))
