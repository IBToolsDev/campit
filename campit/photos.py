# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Photos and other files of people, which stay private: anyone on the internet can open a public file.

The web app never gets the address of the file. It asks `get_photo` for the photo of a person, which first
checks who asks.
"""

import hashlib
from base64 import b64encode
from collections.abc import Iterable
from io import BytesIO
from mimetypes import guess_type
from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.model.document import Document
from PIL import Image, ImageOps

from campit.cmp_camp.household import check_can_edit, check_can_see
from campit.cmp_camp.seats import retry_when_busy

# Their files are never public.
PRIVATE_DOCTYPES = (
	"Cmp Person",
	"Cmp Household",
	"Cmp Registration",
	"Cmp Form Response",
	"Cmp Authorized Pickup",
	"Cmp Pickup Restriction",
	"Cmp Health Profile",
	"Cmp Medication",
	"Cmp Medication Dose",
	"Cmp Health Visit",
	"Cmp Background Check",
	"Cmp Check In",
	"Cmp Incident",
	"Cmp Decision",
)
# Who owns them, so that nobody opens one because they uploaded it.
CAMP = "Administrator"
# The longest side of a photo that a family adds, in pixels. frontend/src/photo.ts sends no larger one.
LONGEST_SIDE = 800
# The same for a photo on paper, so that the packet of a full camp week stays small enough to send.
LONGEST_SIDE_ON_PAPER = 160
# What a browser may show: a drawing (SVG) can hold a script.
SHOWN_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")


def refuse_public_photo(doc: Document) -> None:
	"""Refuse *doc* when its photo is a public file or a picture on another website."""
	refuse_public_files(doc, "photo")


def refuse_public_files(doc: Document, *fields: str) -> None:
	for field in fields:
		if doc.get(field) and not doc.get(field).startswith("/private/files/"):
			frappe.throw(
				_("This photo is public. Add it again as a private file, so that only the camp sees it.")
				if field == "photo"
				else _("This file is public. Add it again as a private file, so that only the camp sees it.")
			)


def refuse_public_upload(file: Document, method: str | None = None) -> None:
	"""Refuse a public file of one of PRIVATE_DOCTYPES while it is uploaded. After that it would stay public."""
	if file.attached_to_doctype in PRIVATE_DOCTYPES and file.file_url.startswith("/files/"):
		frappe.throw(
			_("A public file can be opened by anyone on the internet. Add it again as a private file.")
		)


def keep_file(file: Document, method: str | None = None) -> None:
	"""Make *file* the camp's own when it is on a record of PRIVATE_DOCTYPES. Frappe opens a private file for its
	owner for ever, lists it and lets them delete it, also when they may not read the record any more.
	"""
	if file.attached_to_doctype in PRIVATE_DOCTYPES and file.owner != CAMP:
		file.db_set("owner", CAMP, update_modified=False)


def keep_files(doc: Document, method: str | None = None) -> None:
	"""`keep_file` for what Frappe attached to *doc* because a field of it holds the address."""
	give_to_camp({"attached_to_doctype": doc.doctype, "attached_to_name": doc.name})


def keep_all_files() -> None:
	"""`keep_file` for the files from before it."""
	give_to_camp({"attached_to_doctype": ("in", PRIVATE_DOCTYPES)})


def give_to_camp(filters: dict) -> None:
	for name in frappe.get_all("File", filters={**filters, "owner": ("!=", CAMP)}, pluck="name"):
		frappe.db.set_value("File", name, "owner", CAMP, update_modified=False)


def get_photo_address(person: str, photo: str | None) -> str | None:
	"""Where the web app gets the *photo* of *person*."""
	return get_address("campit.photos.get_photo", photo, person=person)


def get_address(method: str, photo: str | None, **parameters: str) -> str | None:
	"""The address of *method*, which answers with *photo*. A new photo has a new address, so that it shows at once."""
	if not photo:
		return None
	version = hashlib.sha256(photo.encode()).hexdigest()[:8]
	return f"/api/method/{method}?{urlencode({**parameters, 'v': version})}"


@frappe.whitelist(methods=["GET"])
def get_photo(person: str) -> None:
	"""The photo of *person*, for themselves and for the guardians who may register them."""
	check_can_see(person)
	send_photo(frappe.db.get_value("Cmp Person", person, "photo"))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_photo(person: str) -> str:
	"""Take the uploaded file as the photo of *person*, instead of the one before. Returns its address."""
	check_can_edit(person, for_update=True)
	doc = frappe.get_doc("Cmp Person", person)
	take_photo(doc)
	return get_photo_address(person, doc.photo)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def remove_photo(person: str) -> None:
	check_can_edit(person, for_update=True)
	replace_photo(frappe.get_doc("Cmp Person", person), None)


def send_photo(photo: str | None) -> None:
	"""Answer the request with the file at the address *photo*. The caller checks who may see it."""
	file = photo and frappe.get_doc("File", {"file_url": photo})
	content_type = file and guess_type(file.file_name)[0]
	if content_type not in SHOWN_TYPES:
		frappe.throw(_("There is no photo of this person."), frappe.DoesNotExistError)
	frappe.local.response.update(
		{
			"type": "download",
			"display_content_as": "inline",
			"content_type": content_type,
			"filename": file.file_name,
			"filecontent": file.get_content(),
		}
	)


def take_photo(doc: Document) -> None:
	"""Give *doc* the uploaded file as its photo, instead of the one before."""
	upload = frappe.request.files.get("file")
	if upload:
		# `retry_when_busy` has read it before when it starts over.
		upload.stream.seek(0)
	content = get_small_photo(upload.stream.read() if upload else b"")
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"photo-{frappe.generate_hash(length=10)}.jpg",
			"content": content,
			"is_private": 1,
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
			"attached_to_field": "photo",
		}
	).insert(ignore_permissions=True)
	replace_photo(doc, file.file_url)


def replace_photo(doc: Document, photo: str | None) -> None:
	"""Give *doc* the *photo*, and delete the file of the one before."""
	before = doc.photo
	doc.photo = photo
	doc.save(ignore_permissions=True)
	filters = {"file_url": before, "attached_to_doctype": doc.doctype, "attached_to_name": doc.name}
	for file in frappe.get_all("File", filters=filters, pluck="name") if before and before != photo else ():
		frappe.delete_doc("File", file, ignore_permissions=True, delete_permanently=True)


def get_small_photo(content: bytes, longest_side: int = LONGEST_SIDE) -> bytes:
	"""The picture *content* as a small JPEG. It drops what a phone adds, such as the place where it was taken."""
	try:
		image = Image.open(BytesIO(content), formats=("JPEG", "PNG"))
		image = ImageOps.exif_transpose(image).convert("RGB")
	except (OSError, SyntaxError, Image.DecompressionBombError):
		frappe.throw(_("Choose a photo that is a JPG or PNG file."))
	image.thumbnail((longest_side, longest_side))
	small = BytesIO()
	image.save(small, "JPEG", quality=85)
	return small.getvalue()


def embed_photos(photos: Iterable[str | None]) -> dict[str, str]:
	"""{address of a file: the picture itself, small, for the `src` of a print}. The caller checks who may see them.

	A print has no address of a private file in it, because whoever makes the PDF may not open that file. One that
	nobody can read any more is missing here, and the print shows an empty frame.
	"""
	embedded = {}
	for photo in {photo for photo in photos if photo}:
		file = frappe.db.get_value("File", {"file_url": photo})
		try:
			# Without encodings, or Frappe reads a file as text when it can.
			content = frappe.get_doc("File", file).get_content(encodings=()) if file else b""
			picture = get_small_photo(content, LONGEST_SIDE_ON_PAPER)
		except OSError:
			continue
		except frappe.ValidationError:
			frappe.clear_last_message()
			continue
		embedded[photo] = f"data:image/jpeg;base64,{b64encode(picture).decode()}"
	return embedded
