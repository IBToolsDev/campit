# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The health form of a family: whose they fill in, what silence means, and two parents at once."""

from io import BytesIO

import frappe
from frappe.utils import nowdate, set_request

from campit.cmp_camp.derived import ADULT
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import (
	FAMILY_FIELDS,
	NOT_REVIEWED,
	REVIEW_FIELDS,
	SHARED_GROUPS,
)
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_health.review import review
from campit.health_form import (
	copy_from,
	get_health_form,
	get_missing,
	remove_document,
	remove_medication,
	save_health_form,
	save_medication,
	upload_document,
)
from campit.tests.people import make_person, make_user
from campit.tests.test_family import FamilyTestCase
from campit.tests.test_photos import get_picture
from campit.tests.test_uploads import get_pdf

HEALTHY = {
	"has_allergies": "No",
	"has_special_diet": "No",
	"has_conditions": "No",
	"has_activity_limits": "No",
	"takes_medications": "No",
	"otc_permission": "Yes",
	"emergency_contact_name": "Aunt Carol",
	"emergency_contact_phone": "555-0172",
}
MEDICINE = {"medication_name": "Cetirizine", "dose": "1 tablet", "route": "By Mouth", "other_time": "7:30"}
MEANWHILE = "look at it again"


class HealthFormTestCase(FamilyTestCase):
	def setUp(self):
		super().setUp()
		self.other_parent = make_user("Camp Family")
		home = frappe.get_doc("Cmp Household", self.home)
		home.append(
			"members",
			{"member": make_person("Dan", 41, user=self.other_parent).name, "household_role": ADULT},
		)
		home.save()
		set_request(method="POST", path="/")
		self.addCleanup(delattr, frappe.local, "request")

	def save(
		self, values: dict, modified: str | None = None, user: str | None = None, person: str | None = None
	) -> str:
		return self.call(user or self.parent, save_health_form, person or self.ben, values, modified)

	def get(self, person: str | None = None, user: str | None = None) -> dict:
		return self.call(user or self.parent, get_health_form, person or self.ben)

	def add_sibling(self) -> str:
		lily = make_person("Lily", 6).name
		home = frappe.get_doc("Cmp Household", self.home)
		home.append("members", {"member": lily, "household_role": "Child"})
		home.save()
		return lily

	def get_profile(self):
		return frappe.get_doc("Cmp Health Profile", {"person": self.ben})

	def refuse_meanwhile(self, method, *args, **kwargs) -> None:
		with self.assertRaisesRegex(frappe.ValidationError, MEANWHILE):
			self.call(self.other_parent, method, *args, **kwargs)


class TestAccess(HealthFormTestCase):
	def test_every_method_refuses_a_person_of_another_family(self):
		self.save(HEALTHY)
		medication = make_medication(self.anna).name
		calls = (
			(get_health_form, self.ben),
			(save_health_form, self.ben, {"diet": "Vegetarian"}),
			(copy_from, self.ben, self.ben),
			(save_medication, self.ben, None, MEDICINE),
			(remove_medication, self.ben, medication),
			(remove_document, self.ben, "insurance_card"),
		)
		for user in (self.neighbor, self.lodger, make_user("Camp Family"), make_user("Camp Office")):
			for method, *args in calls:
				with self.subTest(method.__name__), self.assertRaises(frappe.PermissionError):
					self.call(user, method, *args)
			with self.subTest("upload_document"), self.assertRaises(frappe.PermissionError):
				self.upload(user, get_picture())
		self.assertIsNone(self.get_profile().diet)

	def upload(self, user: str, content: bytes) -> str:
		set_request(method="POST", path="/", data={"file": (BytesIO(content), "Ben asthma.jpg")})
		return self.call(user, upload_document, self.ben, "insurance_card")

	def test_nobody_copies_from_a_child_of_another_family(self):
		self.save(HEALTHY, user=self.neighbor, person=self.clara)
		self.assertRaises(frappe.PermissionError, self.call, self.parent, copy_from, self.ben, self.clara)
		self.assertEqual(self.get()["same_as"], [])

	def test_an_adult_fills_in_their_own(self):
		self.save(HEALTHY, user=self.lodger, person=self.paul)
		self.assertEqual(self.get(self.paul, self.lodger)["values"]["emergency_contact_name"], "Aunt Carol")
		self.assertRaises(frappe.PermissionError, self.get, self.paul, self.parent)

	def test_a_child_with_a_login_asks_a_guardian(self):
		self.save(HEALTHY)
		child = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", child)
		for method, *args in ((get_health_form, self.ben), (save_health_form, self.ben, {"diet": "Vegan"})):
			with self.subTest(method.__name__), self.assertRaisesRegex(frappe.PermissionError, "guardian"):
				self.call(child, method, *args)

	def test_a_family_cannot_write_what_belongs_to_the_nurse(self):
		for field in (*REVIEW_FIELDS, "confirmed_by_family_on", "insurance_card", "person", "owner", "name"):
			with self.subTest(field), self.assertRaises(frappe.ValidationError):
				self.save({field: "Reviewed"})
		for field in ("status", "count_received", "event", "registration", "person"):
			with self.subTest(field), self.assertRaises(frappe.ValidationError):
				self.call(self.parent, save_medication, self.ben, None, {**MEDICINE, field: "Accepted"})
		self.assertFalse(frappe.db.exists("Cmp Health Profile", {"person": self.ben}))

	def test_the_family_reads_nothing_that_the_nurse_wrote(self):
		self.save({**HEALTHY, "has_conditions": "Yes", "conditions": "Asthma"})
		profile = self.get_profile()
		with self.set_user(make_user("Camp Nurse")):
			review(
				profile.name, "Needs Follow-Up", "Slow walker", "No hiking", profile.version, "How bad is it?"
			)
		form = self.get()
		self.assertEqual(set(form["values"]), set(FAMILY_FIELDS))
		for text in ("Slow walker", "No hiking", "How bad is it?"):
			self.assertNotIn(text, frappe.as_json(form))


class TestAnswers(HealthFormTestCase):
	def test_a_new_form_has_no_answer(self):
		form = self.get()
		self.assertIsNone(form["modified"])
		self.assertEqual(set(form["values"].values()), {None})
		self.assertEqual((form["medications"], form["confirmed_on"]), ([], None))
		self.assertFalse(form["waiting_for_nurse"])

	def test_each_step_keeps_the_others(self):
		modified = self.save({"has_allergies": "Yes", "food_allergies": " Peanuts "})
		modified = self.save({"has_special_diet": "No"}, modified)
		form = self.get()
		self.assertEqual((form["modified"], form["values"]["food_allergies"]), (modified, "Peanuts"))
		self.assertEqual((form["values"]["has_special_diet"], form["values"]["has_conditions"]), ("No", None))

	def test_the_form_says_what_is_missing(self):
		self.save({"has_allergies": "Yes", "has_special_diet": "Yes", "takes_medications": "Yes"})
		self.assertEqual(
			set(get_missing(self.get_profile())),
			{
				"allergies",
				"allergy_severity",
				"needs_epinephrine",
				"diet",
				"has_conditions",
				"has_activity_limits",
				"takes_medications",
				"otc_permission",
				"emergency_contact_name",
			},
		)

	def test_a_name_without_a_phone_is_no_contact(self):
		self.save({**HEALTHY, "emergency_contact_phone": None, "emergency_contact_2_phone": "555-0173"})
		self.assertEqual(set(get_missing(self.get_profile())), {"emergency_contact_name"})
		self.save({"emergency_contact_2_name": "Uncle Jim"}, self.get()["modified"])
		self.assertEqual(get_missing(self.get_profile()), {})

	def test_a_finished_form_that_lacks_an_answer_is_not_finished(self):
		modified = self.save(HEALTHY)
		frappe.db.set_value(
			"Cmp Health Profile",
			{"person": self.ben},
			"confirmed_by_family_on",
			nowdate(),
			update_modified=False,
		)
		modified = self.save({"emergency_contact_name": "Aunt Carol Lee"}, modified)
		self.assertIsNotNone(self.get_profile().confirmed_by_family_on)
		self.save({"has_conditions": "Yes"}, modified)
		self.assertIsNone(self.get_profile().confirmed_by_family_on)

	def test_what_does_not_fit_is_refused(self):
		for values in (
			{"has_allergies": "Maybe"},
			{"physician_name": "x" * 141},
			{"emergency_contact_phone": "call me"},
			{"conditions": ["Asthma"]},
		):
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				self.save(values)
		for time in ("later", "25:00"):
			with self.subTest(time), self.assertRaises(frappe.ValidationError):
				self.call(self.parent, save_medication, self.ben, None, {**MEDICINE, "other_time": time})

	def test_an_emergency_phone_number_can_be_called(self):
		"""Someone types "911" or half a number, and at camp nobody answers."""
		for field in ("emergency_contact_phone", "emergency_contact_2_phone"):
			for phone in ("911", "+1 555 23", "(555) 010 ext"):
				with (
					self.subTest(field, phone=phone),
					self.assertRaisesRegex(frappe.InvalidPhoneNumberError, "at least 7 digits"),
				):
					self.save({field: phone})
		modified = self.save({"emergency_contact_phone": "+49 30 1234567", "physician_phone": "911"})
		self.save({"emergency_contact_2_phone": "555 0172"}, modified)

	def test_a_sibling_takes_the_contacts(self):
		self.save(HEALTHY)
		lily = self.add_sibling()
		self.assertEqual(self.get(lily)["same_as"], [{"person": self.ben, "first_name": "Ben"}])
		modified = self.save({"physician_name": "Dr. Lane"}, person=lily)

		new = self.call(self.parent, copy_from, lily, self.ben, modified)
		self.assertEqual(self.call(self.parent, copy_from, lily, self.ben, modified), new, "A second try")
		values = self.get(lily)["values"]
		self.assertEqual(
			(values["emergency_contact_name"], values["physician_name"]), ("Aunt Carol", "Dr. Lane")
		)
		self.assertIsNone(values["has_allergies"], "Nobody answered for Lily")

	def test_a_number_never_comes_behind_another_name(self):
		"""One phone number is that of a doctor or an aunt whom the other form does not name."""
		self.save(
			{
				**HEALTHY,
				"emergency_contact_phone": None,
				"physician_name": "Dr. Kim",
				"insurance_policy_number": "PX-4471",
			}
		)
		lily = self.add_sibling()
		modified = self.save(
			{
				"emergency_contact_name": "Uncle Jim",
				"emergency_contact_phone": "555-0173",
				"emergency_contact_2_name": "Aunt Ruth",
				"emergency_contact_2_phone": "555-0174",
				"physician_name": "Dr. Lane",
				"physician_phone": "555-0171",
				"insurance_company": "Beta Insurance",
			},
			person=lily,
		)
		self.call(self.parent, copy_from, lily, self.ben, modified)
		values = self.get(lily)["values"]
		self.assertEqual(
			{field: values[field] for group in SHARED_GROUPS for field in group},
			{
				"emergency_contact_name": "Aunt Carol",
				"emergency_contact_phone": None,
				"emergency_contact_2_name": "Aunt Ruth",
				"emergency_contact_2_phone": "555-0174",
				"physician_name": "Dr. Kim",
				"physician_phone": None,
				"insurance_company": None,
				"insurance_policy_number": "PX-4471",
			},
		)


class TestTwoParents(HealthFormTestCase):
	def test_nobody_overwrites_what_they_have_not_seen(self):
		first = self.save({"has_allergies": "Yes", "food_allergies": "Peanuts"})
		self.refuse_meanwhile(save_health_form, self.ben, {"has_allergies": "No"}, None)
		second = self.save({"has_special_diet": "No"}, first)
		self.refuse_meanwhile(save_health_form, self.ben, {"has_allergies": "No"}, first)
		self.refuse_meanwhile(save_medication, self.ben, None, MEDICINE, first)
		self.refuse_meanwhile(save_health_form, self.ben, {"has_special_diet": "No"}, first)
		self.save({"has_conditions": "No"}, second, user=self.other_parent)
		self.assertEqual(self.get()["values"]["food_allergies"], "Peanuts")

	def test_a_second_try_gives_the_first_answer(self):
		for values in (HEALTHY, {"has_allergies": "No", "food_allergies": "Peanuts"}, {"diet": "Vegetarian"}):
			with self.subTest(values):
				seen = self.get()["modified"]
				self.assertEqual(self.save(values, seen), self.save(values, seen))
		self.assertEqual(frappe.db.count("Cmp Health Profile", {"person": self.ben}), 1)

	def test_a_change_waits_for_the_nurse_and_the_same_again_does_not(self):
		modified = self.save(HEALTHY)
		profile = self.get_profile()
		with self.set_user(make_user("Camp Nurse")):
			review(profile.name, "Reviewed", None, None, modified)
		modified = self.get()["modified"]
		self.assertEqual(self.save(HEALTHY, modified), modified)
		self.assertEqual(self.get_profile().review_status, "Reviewed")
		self.save({"medical_notes": "Homesick at night"}, modified)
		self.assertEqual(self.get_profile().review_status, NOT_REVIEWED)


class TestMedications(HealthFormTestCase):
	def add(self, modified: str | None = None, **values) -> dict:
		return self.call(self.parent, save_medication, self.ben, None, {**MEDICINE, **values}, modified)

	def test_a_medicine_of_the_family_waits_for_the_nurse(self):
		added = self.add(self.save({"has_allergies": "No"}))
		self.assertEqual(self.add(None), added, "A second try")
		doc = frappe.get_doc("Cmp Medication", added["medication"])
		self.assertEqual(
			(doc.status, doc.person, doc.event, doc.registration), ("Pending", self.ben, None, None)
		)
		form = self.get()
		[row] = form["medications"]
		self.assertEqual((row["other_time"], row["can_edit"], row["at_dinner"]), ("07:30", True, None))
		self.assertEqual((form["modified"], form["values"]["takes_medications"]), (added["modified"], "Yes"))
		self.assertEqual(form["medication_names"], ["Cetirizine"])

	def test_the_family_changes_and_removes_it(self):
		added = self.add()
		change = {"dose": "2 tablets"}
		modified = self.call(
			self.parent, save_medication, self.ben, added["medication"], change, added["modified"]
		)
		self.assertEqual(self.get()["medications"][0]["dose"], "2 tablets")
		self.refuse_meanwhile(remove_medication, self.ben, added["medication"], added["modified"])

		args = (remove_medication, self.ben, added["medication"], modified["modified"])
		self.assertEqual(self.call(self.parent, *args), self.call(self.parent, *args), "A second try")
		self.assertFalse(frappe.db.exists("Cmp Medication", added["medication"]))
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_name": added["medication"]}))

	def test_an_open_form_takes_back_nothing_that_the_nurse_corrected(self):
		"""Of a medicine or of another one: the form shows them all again."""
		added = self.add()
		medicine = frappe.get_doc("Cmp Medication", added["medication"])
		seen, nurse = added["modified"], make_user("Camp Nurse")
		self.call(nurse, medicine.update({"dose": "Half a tablet"}).save)
		old = (save_medication, self.ben, added["medication"], {"dose": "1 tablet", "at_lunch": 1})
		self.refuse_meanwhile(*old, seen)
		self.refuse_meanwhile(remove_medication, self.ben, added["medication"], seen)
		self.assertEqual(medicine.reload().dose, "Half a tablet")

		seen = self.get()["modified"]
		self.call(nurse, make_medication, self.ben)
		self.refuse_meanwhile(*old, seen)
		self.call(self.parent, *old, self.get()["modified"])
		self.assertEqual(medicine.reload().at_lunch, 1)

	def test_a_medicine_that_the_camp_has_stays(self):
		"""Until the camp week is over, or the nurse has stopped it. The family reads what she decided, and never why."""
		added = self.add()
		medication = added["medication"]
		self.assertEqual(self.get()["medications"][0]["camp_status"], None)
		week = make_open_session(title="Junior Week")
		place = make_registration(week, frappe.get_doc("Cmp Person", self.ben))
		copy = make_medication(
			self.ben,
			family_medication=medication,
			registration=place.name,
			event=week.name,
			status="Accepted",
			stop_reason="A secret",
		)
		[row] = self.get()["medications"]
		self.assertEqual(
			(row["can_edit"], row["camp_status"], row["camp_week"]), (False, "Accepted", "Junior Week")
		)
		for method, *args in ((save_medication, {"dose": "9"}), (remove_medication,)):
			with self.assertRaisesRegex(frappe.ValidationError, "camp has this medicine"):
				self.call(self.parent, method, self.ben, medication, *args, added["modified"])

		copy.db_set("status", "Stopped")
		[row] = self.get()["medications"]
		self.assertEqual((row["can_edit"], row["camp_status"]), (True, "Stopped"))
		self.assertNotIn("A secret", frappe.as_json(self.get()))
		self.call(self.parent, remove_medication, self.ben, medication, added["modified"])
		self.assertEqual(copy.reload().family_medication, None, "The copy and its doses stay")

	def test_another_child_s_medicine_is_not_touched(self):
		theirs = make_medication(self.clara).name
		modified = self.save(HEALTHY)
		with self.assertRaises(frappe.ValidationError):
			self.call(self.parent, save_medication, self.ben, theirs, {"dose": "9"}, modified)
		self.assertEqual(self.call(self.parent, remove_medication, self.ben, theirs, modified), modified)
		self.assertEqual(frappe.db.get_value("Cmp Medication", theirs, "dose"), "1 tablet")

	def test_a_no_is_refused_while_there_is_a_medicine(self):
		added = self.add()
		with self.assertRaisesRegex(frappe.ValidationError, "Remove them"):
			self.save({"takes_medications": "No"}, added["modified"])
		modified = self.call(self.parent, remove_medication, self.ben, added["medication"], added["modified"])
		self.save({"takes_medications": "No"}, modified)


class TestDocuments(HealthFormTestCase):
	def upload(
		self, content: bytes, modified: str | None = None, field: str = "insurance_card", **options
	) -> str:
		set_request(method="POST", path="/", data={"file": (BytesIO(content), "Ben asthma card.jpg")})
		return self.call(
			options.get("user", self.parent),
			upload_document,
			options.get("person", self.ben),
			field,
			modified,
		)

	def get_files(self) -> list:
		filters = {"attached_to_doctype": "Cmp Health Profile", "attached_to_name": self.get_profile().name}
		return frappe.get_all(
			"File", filters=filters, fields=["file_name", "is_private", "attached_to_field", "name"]
		)

	def test_a_document_is_attached_at_once_and_tells_nothing_by_its_name(self):
		modified = self.upload(get_picture())
		[file] = self.get_files()
		self.assertEqual((file.is_private, file.attached_to_field), (1, "insurance_card"))
		self.assertNotIn("asthma", file.file_name)
		form = self.get()
		self.assertEqual(
			(str(form["documents"]["insurance_card"]), form["modified"]), (frappe.utils.nowdate(), modified)
		)
		self.assertNotIn("/private/files", frappe.as_json(form))

	def test_a_new_one_replaces_it_and_a_second_try_does_not(self):
		first = self.upload(get_picture())
		seen = first
		second = self.upload(get_pdf(), seen)
		self.assertEqual(self.upload(get_pdf(), seen), second, "A second try")
		self.assertEqual(len(self.get_files()), 1)
		with self.assertRaisesRegex(frappe.ValidationError, MEANWHILE):
			self.upload(get_picture((600, 600)), seen, user=self.other_parent)
		self.assertEqual(self.get()["modified"], second)

	def test_a_document_goes_for_good(self):
		added = self.upload(get_picture())
		[file] = self.get_files()
		removed = self.call(self.parent, remove_document, self.ben, "insurance_card", added)
		self.assertEqual(self.call(self.parent, remove_document, self.ben, "insurance_card", added), removed)
		self.assertEqual((self.get_files(), self.get()["documents"]["insurance_card"]), ([], None))
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_name": file.name}))

	def test_only_the_two_documents_are_taken(self):
		for field in ("conditions", "person", "photo", ""):
			with self.subTest(field), self.assertRaises(frappe.ValidationError):
				self.upload(get_picture(), field=field)
		self.assertFalse(frappe.db.exists("Cmp Health Profile", {"person": self.ben}))

	def test_the_other_parent_copies_the_insurance_with_its_card(self):
		modified = self.upload(get_picture(), field="insurance_card")
		self.save(HEALTHY, modified)
		dan = frappe.db.get_value("Cmp Person", {"user": self.other_parent})
		self.call(self.other_parent, copy_from, dan, self.ben)
		[theirs] = frappe.get_all(
			"File",
			filters={
				"attached_to_doctype": "Cmp Health Profile",
				"attached_to_name": frappe.db.get_value("Cmp Health Profile", {"person": dan}),
			},
		)
		self.assertNotEqual(theirs.name, self.get_files()[0].name)
		modified = self.get()["modified"]
		self.call(self.parent, remove_document, self.ben, "insurance_card", modified)
		self.assertIsNotNone(self.get(dan, self.other_parent)["documents"]["insurance_card"])
		self.assertTrue(frappe.get_doc("File", theirs.name).get_content())

	def test_the_card_goes_with_its_insurance(self):
		"""A card is copied, stays or goes as the insurance does. A PDF is a card too."""
		beta = {"insurance_company": "Beta Insurance"}
		lily = self.add_sibling()

		def copy_to_lily() -> str | None:
			"""The content of the card of Lily after it."""
			seen = self.get(lily)["modified"]
			new = self.call(self.parent, copy_from, lily, self.ben, seen)
			self.assertEqual(self.call(self.parent, copy_from, lily, self.ben, seen), new, "A second try")
			cards = {"attached_to_doctype": "Cmp Health Profile", "attached_to_field": "insurance_card"}
			cards["attached_to_name"] = frappe.db.get_value("Cmp Health Profile", {"person": lily})
			files = [frappe.get_doc("File", name) for name in frappe.get_all("File", cards, pluck="name")]
			self.assertLessEqual(len(files), 1)
			return files[0].get_content(encodings=[]) if files else None

		self.save({**HEALTHY, **beta}, self.upload(get_pdf()))
		self.upload(get_picture(), person=lily)
		self.assertEqual(copy_to_lily(), get_pdf(), "Her card is that of another insurance")

		self.upload(get_picture(), self.get(lily)["modified"], person=lily)
		self.assertNotEqual(copy_to_lily(), get_pdf(), "Her card is a newer one of the same insurance")

		modified = self.get()["modified"]
		modified = self.call(self.parent, remove_document, self.ben, "insurance_card", modified)
		self.save({"insurance_company": "Gamma Insurance"}, modified)
		self.assertIsNone(copy_to_lily())
		self.assertEqual(self.get(lily)["values"]["insurance_company"], "Gamma Insurance")
