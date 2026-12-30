# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The photo of a person: who sees it, and what Campit keeps of the file that a family sends."""

from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.utils import add_years, nowdate, set_request
from PIL import Image

from campit.photos import get_photo, remove_photo, replace_photo, save_photo
from campit.tests.test_family import FamilyTestCase


def get_picture(size: tuple[int, int] = (1200, 900), kind: str = "JPEG", **options) -> bytes:
	picture = BytesIO()
	Image.new("RGB", size, "green").save(picture, kind, **options)
	return picture.getvalue()


class TestPhotos(FamilyTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.local.response.clear)
		set_request(method="POST", path="/")
		self.addCleanup(delattr, frappe.local, "request")

	def send(self, user: str, person: str, content: bytes, name: str = "ben.jpg") -> str:
		set_request(method="POST", path="/", data={"file": (BytesIO(content), name)})
		return self.call(user, save_photo, person)

	def get_files(self) -> list[frappe._dict]:
		filters = {"attached_to_doctype": "Cmp Person", "attached_to_name": self.ben}
		return frappe.get_all("File", filters=filters, fields=["file_url", "is_private"])

	def test_the_family_sees_the_photo_and_nobody_else(self):
		address = self.send(self.parent, self.ben, get_picture())
		self.assertIn(self.ben, address)
		self.assertNotIn("/files/", address)

		self.call(self.parent, get_photo, self.ben)
		response = frappe.local.response
		self.assertEqual((response.content_type, response.display_content_as), ("image/jpeg", "inline"))
		self.assertEqual(Image.open(BytesIO(response.filecontent)).size, (800, 600))
		for user in (self.lodger, self.neighbor, "Guest"):
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, self.call, user, get_photo, self.ben)

	def test_a_guardian_sees_the_photo_of_a_grown_child_and_changes_it_no_more(self):
		self.send(self.parent, self.ben, get_picture())
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.call(self.parent, get_photo, self.ben)
		self.assertRaises(frappe.PermissionError, self.call, self.parent, remove_photo, self.ben)

	def test_only_the_family_changes_the_photo(self):
		for user in (self.lodger, self.neighbor):
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, self.send, user, self.ben, get_picture())
				self.assertRaises(frappe.PermissionError, self.call, user, remove_photo, self.ben)
		self.assertEqual(self.get_files(), [])

	def test_a_new_photo_takes_the_place_of_the_old_one(self):
		first = self.send(self.parent, self.ben, get_picture())
		second = self.send(self.parent, self.ben, get_picture((300, 300), "PNG"), "ben.png")
		self.assertNotEqual(first, second)
		photo = frappe.db.get_value("Cmp Person", self.ben, "photo")
		self.assertEqual(self.get_files(), [{"file_url": photo, "is_private": 1}])

		self.call(self.parent, remove_photo, self.ben)
		self.assertEqual(self.get_files(), [])
		self.assertRaises(frappe.DoesNotExistError, self.call, self.parent, get_photo, self.ben)

	def test_a_request_that_starts_over_reads_the_photo_again(self):
		"""The database can stop it after it has read the upload."""
		errors = [frappe.QueryDeadlockError, None]

		def replace(doc, photo):
			if error := errors.pop(0):
				raise error
			replace_photo(doc, photo)

		# A rollback would take away the family of this test.
		with patch.object(frappe.db, "rollback"), patch("campit.photos.replace_photo", replace):
			self.send(self.parent, self.ben, get_picture())
		self.assertEqual(errors, [])
		self.assertTrue(frappe.db.get_value("Cmp Person", self.ben, "photo"))

	def test_the_place_where_a_photo_was_taken_is_not_kept(self):
		exif = Image.Exif()
		exif.get_ifd(0x8825)[1] = "N"
		exif[0x010F] = "Phone Maker"
		content = get_picture(exif=exif)
		self.assertIn(b"Phone Maker", content)
		self.send(self.parent, self.ben, content)
		self.call(self.parent, get_photo, self.ben)
		self.assertFalse(Image.open(BytesIO(frappe.local.response.filecontent)).getexif())

	def test_only_a_picture_is_a_photo(self):
		for content in (b"", b"<svg onload='alert(1)'/>", get_picture()[:400], get_picture(kind="GIF")):
			with self.subTest(content[:10]):
				self.assertRaises(frappe.ValidationError, self.send, self.parent, self.ben, content)

	def test_a_file_that_the_office_attached_shows_only_as_a_picture(self):
		file = {"doctype": "File", "file_name": "ben.svg", "content": "<svg/>", "is_private": 1}
		photo = frappe.get_doc(file).insert().file_url
		frappe.db.set_value("Cmp Person", self.ben, "photo", photo)
		self.assertRaises(frappe.DoesNotExistError, self.call, self.parent, get_photo, self.ben)
