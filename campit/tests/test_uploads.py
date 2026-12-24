# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The files that a family adds to a form: which ones Campit takes, what it keeps, and who opens them."""

from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.utils import set_request
from PIL import Image
from pypdf import PdfWriter

from campit import uploads
from campit.cmp_camp.questions import check_answers
from campit.cmp_camp.test_questions import make_form
from campit.tests.people import make_user
from campit.tests.test_family import FamilyTestCase
from campit.tests.test_photos import get_picture


def get_pdf(script: str | None = None) -> bytes:
	writer, content = PdfWriter(), BytesIO()
	writer.add_blank_page(72, 72)
	if script:
		writer.add_js(script)
	writer.write(content)
	return content.getvalue()


class TestUploads(FamilyTestCase):
	def setUp(self):
		super().setUp()
		set_request(method="POST", path="/")
		self.addCleanup(delattr, frappe.local, "request")

	def send(self, user: str, content: bytes | None, name: str = "form.jpg") -> str:
		"""The address of the file that *user* uploads."""
		data = {} if content is None else {"file": (BytesIO(content), name)}
		set_request(method="POST", path="/", data=data)
		return self.call(user, uploads.add_file)["file_url"]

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
