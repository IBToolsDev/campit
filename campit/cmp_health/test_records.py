# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Making one health form out of two, and deleting one, with nothing left behind but a note of who did it."""

import frappe
from frappe.model.document import Document
from frappe.model.rename_doc import update_document_title
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit import hooks
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.records import compare_profiles, delete_health_records, join_profiles
from campit.sealed import SEALED_DOCTYPES
from campit.tests.logs import empty_log, get_rows
from campit.tests.people import make_person, make_user
from campit.tests.test_photos import get_picture
from campit.uploads import save_upload


class RecordsTestCase(IntegrationTestCase):
	def setUp(self):
		self.nurse = make_user("Camp Nurse")
		self.anna, self.ann = make_person("Anna", 10).name, make_person("Ann", 10).name
		self.kept = make_profile(self.anna, food_allergies="Peanuts")
		self.doubled = make_profile(self.ann, food_allergies="Peanuts and cashews", physician_name="Dr. Lane")
		empty_log("Access Log")

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def assert_gone(self, doctype: str, name: str) -> None:
		self.assertFalse(frappe.db.exists(doctype, name))
		copy = {"deleted_doctype": doctype, "deleted_name": name}
		self.assertFalse(frappe.db.exists("Deleted Document", copy))


class TestJoin(RecordsTestCase):
	def test_the_nurse_sees_both(self):
		found = self.call(self.nurse, compare_profiles, self.kept.name, self.doubled.name)
		self.assertIn(
			{"label": "Food Allergies", "values": ["Peanuts", "Peanuts and cashews"]}, found["rows"]
		)
		self.assertIn({"label": "Physician", "values": [None, "Dr. Lane"]}, found["rows"])
		self.assertNotIn("Conditions", [row["label"] for row in found["rows"]], "Nobody filled it in")
		self.assertEqual(len(get_rows("Access Log")), 1)

	def test_one_stays_with_the_medicines_of_both(self):
		medicines = [make_medication(self.anna).name, make_medication(self.ann).name]
		self.doubled.reload()
		self.call(self.nurse, join_profiles, self.kept.name, self.doubled.name, self.doubled.version)

		self.assert_gone("Cmp Health Profile", self.doubled.name)
		rows = frappe.get_all(
			"Cmp Medication", filters={"name": ("in", medicines)}, fields=["person", "person_name"]
		)
		self.assertEqual({(row.person, row.person_name) for row in rows}, {(self.anna, "Anna Testfamily")})
		[log] = get_rows("Access Log")
		self.assertEqual((log.user, log.reference_document), (self.nurse, self.kept.name))
		self.assertIn(self.doubled.name, log.filters)
		self.assertNotIn("cashews", frappe.as_json(log))

	def test_a_no_to_medicines_is_a_yes_when_the_other_form_has_one(self):
		self.kept.update({"takes_medications": "No"}).save()
		week = make_open_session()
		place = make_registration(week, frappe.get_doc("Cmp Person", self.ann))
		returned = make_medication(self.ann, registration=place.name, event=week.name, status="Returned")
		place.db_set("status", "Cancelled")
		doubled = self.doubled.reload().version
		self.call(self.nurse, join_profiles, self.kept.name, self.doubled.name, doubled)
		self.assertEqual(self.kept.reload().takes_medications, "No", "The family has none")
		self.assertEqual(returned.reload().person, self.anna)

		third = make_profile(make_person("Annie", 10).name)
		make_medication(third.person)
		self.call(self.nurse, join_profiles, self.kept.name, third.name, third.reload().version)
		self.assertEqual(self.kept.reload().takes_medications, "Yes")

	def test_the_child_at_camp_keeps_the_medicines(self):
		week = make_open_session(start_date=add_days(nowdate(), -1), end_date=add_days(nowdate(), 3))
		place = make_registration(week, frappe.get_doc("Cmp Person", self.ann), override_reason="Yes")

		def refuse() -> None:
			with self.assertRaisesRegex(frappe.ValidationError, "This camper is at camp"):
				self.call(
					self.nurse,
					join_profiles,
					self.kept.name,
					self.doubled.name,
					self.doubled.reload().version,
				)

		copy = make_medication(self.ann, registration=place.name, event=week.name, status="Accepted")
		refuse()
		copy.save_by_code(status="Returned")
		make_check_in(place)
		refuse()

		seen = self.kept.reload().version
		self.call(self.nurse, join_profiles, self.doubled.name, self.kept.name, seen)
		self.assert_gone("Cmp Health Profile", self.kept.name)

	def test_who_comes_to_camp_keeps_the_health_form(self):
		"""Also a day camper who is at home for the night, or who comes tomorrow and has no medicine at all."""
		ann, anna = (frappe.get_doc("Cmp Person", person) for person in (self.ann, self.anna))
		for first, last in ((-1, 3), (1, 5)):
			week = make_open_session(
				start_date=add_days(nowdate(), first), end_date=add_days(nowdate(), last)
			)
			place = make_registration(week, ann, override_reason="Yes")
			with (
				self.subTest(first),
				self.assertRaisesRegex(frappe.ValidationError, "is registered for a camp week"),
			):
				self.join(self.kept, self.doubled)
			place.db_set("status", "Cancelled")

		place.db_set("status", "Confirmed")
		make_registration(week, anna, override_reason="Yes")
		self.join(self.kept, self.doubled)
		self.assert_gone("Cmp Health Profile", self.doubled.name)

	def join(self, keep: Document, remove: Document) -> None:
		self.call(self.nurse, join_profiles, keep.name, remove.name, remove.reload().version)

	def test_a_form_that_changed_meanwhile_is_not_deleted(self):
		seen = self.doubled.version
		self.doubled.update({"conditions": "Asthma"}).save()
		with self.assertRaisesRegex(frappe.ValidationError, "look at it again"):
			self.call(self.nurse, join_profiles, self.kept.name, self.doubled.name, seen)
		with self.assertRaisesRegex(frappe.ValidationError, "two health forms"):
			self.call(self.nurse, join_profiles, self.kept.name, self.kept.name, self.kept.version)
		self.assertTrue(frappe.db.exists("Cmp Health Profile", self.doubled.name))

	def test_only_camp_health_compares_joins_and_deletes(self):
		for profile in ("Camp Office", "Camp Treasurer", "Camp Counselor", "Camp Family"):
			user = make_user(profile)
			for method, *args in (
				(compare_profiles, self.kept.name, self.doubled.name),
				(join_profiles, self.kept.name, self.doubled.name, self.doubled.version),
				(delete_health_records, self.anna),
			):
				with self.subTest(profile, method=method.__name__), self.assertRaises(frappe.PermissionError):
					self.call(user, method, *args)
		self.assertEqual(get_rows("Access Log"), [])


class TestMergeOfPeople(RecordsTestCase):
	def merge(self, old: str, new: str) -> None:
		with self.set_user(make_user("Camp Office")):
			update_document_title(doctype="Cmp Person", docname=old, name=new, merge=True)

	def test_two_health_forms_go_to_the_nurse_first(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Ask the nurse to join"):
			self.merge(self.ann, self.anna)
		self.assertTrue(frappe.db.exists("Cmp Person", self.ann))

		self.call(self.nurse, join_profiles, self.doubled.name, self.kept.name, self.kept.version)
		self.merge(self.ann, self.anna)
		profile = self.doubled.reload()
		self.assertEqual((profile.person, profile.person_name), (self.anna, "Anna Testfamily"))

	def test_a_new_name_shows_in_the_health_center(self):
		medicine, version = make_medication(self.anna).name, self.kept.reload().version
		person = frappe.get_doc("Cmp Person", self.anna)
		person.update({"first_name": "Hannah"}).save()
		self.assertEqual(self.kept.reload().person_name, "Hannah Testfamily")
		self.assertEqual(frappe.db.get_value("Cmp Medication", medicine, "person_name"), "Hannah Testfamily")
		self.assertEqual(self.kept.version, version, "The family may have the form open")


class TestDelete(RecordsTestCase):
	def test_nothing_stays_but_a_note(self):
		file = save_upload(get_picture(), "card", self.kept, "insurance_card")
		self.kept.update({"insurance_card": file.file_url}).save()
		medicine = make_medication(self.anna, status="Returned").name

		self.call(self.nurse, delete_health_records, self.anna)
		self.assert_gone("Cmp Health Profile", self.kept.name)
		self.assert_gone("Cmp Medication", medicine)
		self.assert_gone("File", file.name)
		self.assertTrue(frappe.db.exists("Cmp Health Profile", self.doubled.name))
		[log] = get_rows("Access Log")
		self.assertEqual((log.user, log.method), (self.nurse, "Delete Health Records"))
		self.assertIn(self.anna, log.filters)
		self.assertNotIn("Peanuts", frappe.as_json(log))

		self.call(self.nurse, delete_health_records, self.anna)
		self.assertEqual(get_rows("Access Log"), [log], "A second tap deletes nothing")

	def test_a_data_request_of_the_site_gives_no_sealed_record(self):
		"""It would put the whole health form into a file that a System Manager opens."""
		listed = {row["doctype"] for row in hooks.user_data_fields}
		self.assertEqual(listed & set(SEALED_DOCTYPES), set())
