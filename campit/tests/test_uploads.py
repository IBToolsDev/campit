# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The files that a family adds to a form: which ones Campit takes, what it keeps, and who opens them."""

from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.utils import set_request
from PIL import Image
from pypdf import PdfWriter
from pypdf.actions import JavaScript
from pypdf.generic import NameObject

from campit import uploads
from campit.cmp_camp.questions import check_answers
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import insert_as_camp, make_form
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.health_form import upload_document
from campit.hooks import doc_events
from campit.photos import CAMP, PRIVATE_DOCTYPES, keep_all_files, save_photo
from campit.tests.people import make_user
from campit.tests.test_family import FamilyTestCase
from campit.tests.test_photos import get_picture


def get_pdf(script: str | None = None) -> bytes:
	writer, content = PdfWriter(), BytesIO()
	writer.add_blank_page(72, 72)
	if script:
		# pypdf 7 has no add_js, and the pypdf of Frappe 16.50 has no add_open_action.
		writer.root_object[NameObject("/OpenAction")] = JavaScript(script)
	writer.write(content)
	return content.getvalue()


class UploadTestCase(FamilyTestCase):
	def setUp(self):
		super().setUp()
		set_request(method="POST", path="/")
		self.addCleanup(delattr, frappe.local, "request")

	def give(self, content: bytes | None, name: str = "form.jpg"):
		"""Put a file into the request."""
		data = {} if content is None else {"file": (BytesIO(content), name)}
		set_request(method="POST", path="/", data=data)

	def send(self, user: str, content: bytes | None, name: str = "form.jpg") -> str:
		"""The address of the file that *user* uploads."""
		self.give(content, name)
		return self.call(user, uploads.add_file)["file_url"]


class TestUploads(UploadTestCase):
	def test_a_photo_gets_small_and_loses_what_the_phone_added(self):
		exif = Image.Exif()
		exif[0x010F] = "Phone Maker"
		address = self.send(self.parent, get_picture((4000, 3000), exif=exif), "Doctor's note.PNG")
		file = frappe.get_doc("File", {"file_url": address})
		self.assertTrue(
			file.is_private and address.startswith("/private/files/") and address.endswith(".jpg")
		)
		kept = Image.open(BytesIO(file.get_content()))
		self.assertEqual((kept.size, dict(kept.getexif())), ((1600, 1200), {}))

	def test_a_pdf_stays_as_it_is(self):
		content = get_pdf()
		file = frappe.get_doc("File", {"file_url": self.send(self.parent, content, "form.exe")})
		self.assertEqual((file.get_content(encodings=[]), file.file_type), (content, "PDF"))

	def test_other_files_are_refused_in_plain_words(self):
		for content, words in (
			(None, "Choose a file"),
			(b"", "JPG or PNG"),
			(b"<svg onload='alert(1)'/>", "JPG or PNG"),
			(b"MZ\x90\x00", "JPG or PNG"),
			(get_picture()[:400], "JPG or PNG"),
			(b"%PDF-1.7 and then nothing", "cannot be read"),
			(get_pdf("app.alert(1)"), "has a program"),
		):
			with self.subTest(words, start=content and content[:10]):
				with self.assertRaisesRegex(frappe.ValidationError, words):
					self.send(self.parent, content)
		with patch.object(uploads, "get_max_file_size", return_value=100):
			with self.assertRaisesRegex(frappe.ValidationError, "larger than"):
				self.send(self.parent, get_pdf())

	def test_someone_whom_the_camp_does_not_know_uploads_nothing(self):
		for user in ("Guest", make_user("Camp Family")):
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, self.send, user, get_picture())

	def test_the_file_answers_only_for_the_one_who_added_it(self):
		form = make_form([{"label": "Slip", "question_type": "Attach"}])
		answers = {"slip": self.send(self.parent, get_picture())}
		[row] = self.call(self.parent, check_answers, form.name, answers)
		self.assertEqual(row["answer"], answers["slip"])
		self.assertRaises(frappe.ValidationError, self.call, self.neighbor, check_answers, form.name, answers)
		file = frappe.get_doc("File", {"file_url": answers["slip"]})
		self.assertFalse(frappe.has_permission("File", "read", doc=file, user=self.neighbor))

	def test_a_file_of_a_record_belongs_to_its_field(self):
		file = uploads.save_upload(get_pdf(), None, frappe.get_doc("Cmp Person", self.ben), "photo")
		self.assertEqual(
			(file.attached_to_doctype, file.attached_to_name, file.attached_to_field, file.is_private),
			("Cmp Person", self.ben, "photo", 1),
		)


class TestWhoOwnsAFile(UploadTestCase):
	"""Frappe shows a private file to its owner for ever, lists it and lets them delete it."""

	def assert_kept(self, user: str, file: str):
		"""The camp has *file*, and *user*, who uploaded it, reaches it in no way of Frappe."""
		file = frappe.get_doc("File", file)
		self.assertEqual(file.owner, CAMP)
		with self.set_user(user):
			self.assertFalse(file.is_downloadable())
			self.assertEqual(frappe.get_list("File", filters={"file_url": file.file_url}), [])
			self.assertRaises(frappe.PermissionError, frappe.delete_doc, "File", file.name)

	def test_what_a_family_adds_is_the_camps_own_from_then_on(self):
		self.give(get_picture())
		self.call(self.parent, save_photo, self.ben)
		self.give(get_pdf())
		self.call(self.parent, upload_document, self.ben, "insurance_card")
		for doctype in ("Cmp Person", "Cmp Health Profile"):
			with self.subTest(doctype):
				[file] = frappe.get_all(
					"File", {"attached_to_doctype": doctype}, order_by="creation desc", limit=1
				)
				self.assert_kept(self.parent, file.name)

	def test_an_answer_is_theirs_until_they_send_it(self):
		form = make_form([{"label": "Slip", "question_type": "Attach"}])
		address = self.send(self.parent, get_picture())
		[file] = frappe.get_all("File", {"file_url": address}, pluck="name")
		self.assertTrue(frappe.has_permission("File", "read", doc=file, user=self.parent))
		for _time in range(2):
			# The second is a correction with the same file.
			rows = self.call(self.parent, check_answers, form.name, {"slip": address})
			response = self.call(self.parent, insert_as_camp, form, rows)
			[file] = frappe.get_all(
				"File", {"file_url": address, "attached_to_name": response.name}, pluck="name"
			)
			self.assert_kept(self.parent, file)
		self.assertRaises(
			frappe.ValidationError, self.call, self.neighbor, check_answers, form.name, {"slip": address}
		)

	def test_what_the_office_adds_stays_with_the_office(self):
		"""Someone who stops helping in the office keeps neither a court order nor the report of a staff check."""
		check_type = make_type().name
		for field, add in {
			"court_order": lambda file: restrict(self.ben, restricted_name="Dan Hale", court_order=file),
			"report": lambda file: make_check(self.anna, check_type, report=file),
		}.items():
			with self.subTest(field):
				user = make_user("Camp Office")
				file = {
					"doctype": "File",
					"file_name": "paper.pdf",
					"content": get_pdf(),
					"is_private": 1,
				}
				file = self.call(user, frappe.get_doc(file).insert)
				self.call(user, add, file.file_url)
				self.assertEqual(frappe.db.get_value("File", file.name, "attached_to_field"), field)
				with self.set_user(user):
					self.assertTrue(file.reload().is_downloadable())
				frappe.get_doc("User", user).update({"role_profiles": []}).save()
				frappe.db.delete("Has Role", {"parent": user})
				frappe.clear_cache(user=user)
				self.assert_kept(user, file.name)

	def test_the_files_from_before_are_the_camps_too(self):
		file = uploads.save_upload(get_pdf(), None, frappe.get_doc("Cmp Person", self.ben), "photo")
		loose = self.send(self.parent, get_picture())
		file.db_set("owner", self.parent)
		keep_all_files()
		self.assertEqual(file.reload().owner, CAMP)
		self.assertEqual(frappe.db.get_value("File", {"file_url": loose}, "owner"), self.parent)

	def test_no_record_with_a_file_is_forgotten(self):
		kept = {
			doctype
			for doctypes, events in doc_events.items()
			if events.get("on_change") == "campit.photos.keep_files"
			for doctype in doctypes
		}
		attached = {
			doctype
			for doctype in PRIVATE_DOCTYPES
			if frappe.get_meta(doctype).get("fields", {"fieldtype": ("in", ("Attach", "Attach Image"))})
		}
		self.assertEqual(kept, attached)
