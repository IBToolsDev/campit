# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paper of the nurse: each dose with its corrections, a box for each dose that nobody recorded, and no box for one
that nobody should give.
"""

import re

import frappe
from frappe.model.document import Document
from frappe.utils import nowdate

from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.as_needed import record_as_needed
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.med_pass import correct_dose
from campit.cmp_health.medicines import stop
from campit.cmp_health.review import review
from campit.cmp_health.sheets import SHOWN_APART, get_camp_health_sheets, get_camp_mar_sheets
from campit.cmp_health.test_med_pass import MEALS, MedPassTestCase
from campit.cmp_health.test_review import change_as_family
from campit.tests.clock import at
from campit.tests.logs import empty_log, get_rows
from campit.tests.people import make_person

PROFILE, MEDICATION, SESSION = "Cmp Health Profile", "Cmp Medication", "Cmp Session"
MAR, HEALTH = "Camp MAR Sheet", "Camp Health Sheet"
SECRET = "Zebrafish"


class SheetsTestCase(MedPassTestCase):
	def get_mar(self, record: Document | None = None) -> dict:
		"""The sheet of Anna, in her camp week or from *record*."""
		record = record or self.week
		sheets = self.nurse_does(get_camp_mar_sheets, record.doctype, record.name)["sheets"]
		return next(sheet for sheet in sheets if sheet["place"].person == self.person)

	def print(self, name: str, record: Document | None = None) -> str:
		record = record or self.week
		page = self.nurse_does(frappe.get_print, record.doctype, record.name, name)
		return re.sub(r"<style>.*?</style>", "", page, flags=re.DOTALL)

	def read_grid(self, grid: dict) -> dict[str, str]:
		"""{pass: a letter for each day}: "." has no box, "_" is an empty box, and a dose is the first letter of its status."""
		found = {}
		for table in grid["tables"]:
			for row in table["passes"]:
				cells = [
					cell["dose"][-1].status[0] if cell["dose"] else "_" if cell["is_due"] else "."
					for cell in row["cells"]
				]
				found[row["label"]] = found.get(row["label"], "") + "".join(cells)
		return found


class TestGrid(SheetsTestCase):
	"""The camp week began two days ago and ends in four days."""

	def test_a_box_for_each_dose_from_the_first_to_the_last(self):
		copy = self.make_copy(first="12:00", **MEALS)
		self.arrive()
		with at(self.moment("12:10")):
			self.record(copy, "Lunch")
		[grid] = self.get_mar()["grids"]
		self.assertEqual(
			self.read_grid(grid),
			{"Breakfast": "...____", "Lunch": "..G____", "Dinner": ".._____", "Bedtime": ".._____"},
		)
		with at(self.moment("19:00", 1)):
			self.nurse_does(stop, copy.name, "Rash")
		[grid] = self.get_mar()["grids"]
		self.assertEqual(
			self.read_grid(grid),
			{"Breakfast": "..._...", "Lunch": "..G_...", "Dinner": "..__...", "Bedtime": ".._...."},
		)
		self.assertIn("Rash", self.print(MAR))

	def test_the_day_before_camp_every_pass_has_a_box(self):
		"""The nurse has accepted nothing yet, and prints the sheets while the network is still there."""
		week = self.make_running_week("Later Week", 10, 13)
		omar = self.make_camper("Omar", week)
		make_medication(omar.attendee, medication_name="Loratadine", at_dinner=1)
		[sheet] = self.nurse_does(get_camp_mar_sheets, SESSION, week.name)["sheets"]
		self.assertEqual(self.read_grid(sheet["grids"][0]), {"Dinner": "____"})
		self.assertIn("The nurse has not accepted this medicine yet", self.print(MAR, week))

	def test_what_was_accepted_or_refused_waits_no_more(self):
		row = make_medication(self.person, medication_name="Loratadine")
		self.make_copy(status="Refused", family_medication=row.name, refusal_reason="Out of date")
		sheet = self.get_mar()
		self.assertEqual((sheet["grids"], [medicine.name for medicine in sheet["as_needed"]]), ([], []))
		self.assertEqual(sheet["refused"][0].refusal_reason, "Out of date")
		self.assertIn("Out of date", self.print(MAR))

	def test_a_camp_week_of_two_weeks_goes_on_below(self):
		week = self.make_running_week("Long Week", -2, 11)
		omar = self.make_camper("Omar", week)
		make_medication(omar.attendee, at_dinner=1)
		[sheet] = self.nurse_does(get_camp_mar_sheets, SESSION, week.name)["sheets"]
		self.assertEqual([len(table["days"]) for table in sheet["grids"][0]["tables"]], [7, 7])

	def test_the_evening_before_and_the_day_after_the_camp_week(self):
		self.make_copy(first_dose_on=self.moment("18:00", -3))
		check_in = self.arrive(days=-3)
		self.assertEqual(self.read_grid(self.get_mar()["grids"][0]), {"Dinner": "________"})
		with at(self.moment("09:00", 5)):
			self.assertEqual(self.read_grid(self.get_mar()["grids"][0]), {"Dinner": "__________"})
			self.release(check_in, "08:00", 5)
			self.assertEqual(self.read_grid(self.get_mar()["grids"][0]), {"Dinner": "________"})

	def test_every_part_has_the_name_of_the_camper(self):
		"""So that no page of it is without one."""
		copy = self.make_copy(at_breakfast=1)
		self.make_copy(at_dinner=0, is_prn=1, prn_instructions="Hives", first_dose_on=None)
		self.make_copy(status="Refused", refusal_reason="Out of date")
		self.arrive()
		with at(self.moment("08:05")):
			self.record(copy, status="Held", reason="Upset stomach")
		page = self.print(MAR)
		parts = [part for part in page.split("<h2>")[1:] if "<table" in part]
		self.assertEqual(len(parts), 4)
		for part in parts:
			self.assertRegex(part, r"(?s)^[^<]*</h2>\s*<table[^>]*>\s*<thead>.*?Anna Testfamily")

	def test_at_a_day_camp_only_within_its_hours(self):
		hours = {"session_type": "Day Camp Week", "start_time": "08:30", "end_time": "16:00"}
		week = self.make_running_week("Day Camp", 0, 4, **hours)
		omar = self.make_camper("Omar", week)
		make_medication(omar.attendee, **MEALS)
		[sheet] = self.nurse_does(get_camp_mar_sheets, SESSION, week.name)["sheets"]
		self.assertEqual(self.read_grid(sheet["grids"][0]), {"Lunch": "_____"})

	def test_a_dose_whose_pass_has_moved_away_still_shows(self):
		copy = self.make_copy(at_dinner=0, other_time="12:30", at_lunch=1)
		self.arrive()
		with at(self.moment("12:40")):
			self.record(copy, "12:30")
		# Now their own time is the lunch, and has no pass of its own.
		self.set_switch("lunch_time", "12:30")
		[grid] = self.get_mar()["grids"]
		self.assertEqual(self.read_grid(grid)["12:30"][2], "G")


class TestDoses(SheetsTestCase):
	def test_a_correction_stands_beside_the_first_row(self):
		copy = self.make_copy(at_breakfast=1)
		self.arrive()
		with at(self.moment("08:05")):
			dose = self.record(copy)["recorded"]["dose"]
		with at(self.moment("08:20")):
			self.nurse_does(correct_dose, dose, "Missed", None, "It was her brother")
			sheet = self.get_mar()
			page = self.print(MAR)
		[cell] = [
			cell for row in sheet["grids"][0]["tables"][0]["passes"] for cell in row["cells"] if cell["dose"]
		]
		self.assertEqual([row.status for row in cell["dose"]], ["Given", "Missed"])
		self.assertEqual(len(sheet["notes"]), 1)
		self.assertIn("Corrected to Missed. It was her brother", sheet["notes"][0])
		self.assertRegex(page, r'<div class="camp-old">\s*8:05')

	def test_who_wrote_it(self):
		copy = self.make_copy(at_breakfast=1, at_lunch=1)
		self.arrive()
		with at(self.moment("08:05")):
			self.record(copy)
		second = self.give_login(make_person("Paula", 40), "Camp Nurse")
		with at(self.moment("12:05")):
			nurse, self.nurse = self.nurse, second
			self.record(copy, "Lunch")
			self.nurse = nurse
		# Both nurses are "PT", and on every sheet of the camp week each has the same sign.
		self.assertEqual(self.get_mar()["signs"], {"PT": "Phoebe Testfamily", "PT2": "Paula Testfamily"})

	def test_a_registration_that_was_moved_brings_its_doses_along(self):
		copy = self.make_copy(at_breakfast=1)
		self.arrive()
		with at(self.moment("08:05")):
			self.record(copy)
		week = self.make_running_week("Later Week", 7, 11)
		self.anna.db_set("event", week.name)
		self.assertEqual(self.get_mar(week)["signs"], {"PT": "Phoebe Testfamily"})

	def test_nobody_wrote_the_missed_of_the_job(self):
		self.make_copy(at_breakfast=1)
		self.arrive()
		with at(self.moment("17:00")):
			self.run_job()
			sheet = self.get_mar()
		self.assertEqual(sheet["signs"], {})
		self.assertEqual(self.read_grid(sheet["grids"][0])["Breakfast"][2], "M")

	def test_what_belongs_to_no_pass(self):
		own = self.make_copy(
			medication_name="Albuterol",
			at_dinner=0,
			is_prn=1,
			prn_instructions="Wheezing",
			first_dose_on=None,
		)
		self.make_copy(medication_name="Insulin", self_carry=1, first_dose_on=None)
		self.arrive()
		key = frappe.generate_hash(length=20)
		self.nurse_does(record_as_needed, self.person, "Out of breath", key, medication=own.name)
		sheet = self.get_mar()
		self.assertEqual(sheet["grids"], [])
		self.assertEqual([row.medication_name for row in sheet["as_needed"]], ["Albuterol", "Insulin"])
		self.assertEqual([[row.reason for row in chain] for chain in sheet["given"]], [["Out of breath"]])
		page = self.print(MAR)
		for words in ("When: Wheezing", "Carries it themselves", "Out of breath"):
			with self.subTest(words):
				self.assertIn(words, page)

	def test_the_sheet_of_one_medicine_has_all_of_the_camper(self):
		first, second = self.make_copy(medication_name="Albuterol"), self.make_copy(medication_name="Insulin")
		self.make_copy(self.make_camper("Omar"))
		for medicine in (first, second):
			sheets = self.nurse_does(get_camp_mar_sheets, MEDICATION, medicine.name)["sheets"]
			self.assertEqual([len(sheet["grids"]) for sheet in sheets], [2])
		# The whole camp week has the second camper too.
		self.assertEqual(len(self.nurse_does(get_camp_mar_sheets, SESSION, self.week.name)["sheets"]), 2)

	def test_the_allergies_stand_on_top(self):
		self.make_copy()
		page = self.print(MAR)
		self.assertIn("Allergies not known", page)
		make_profile(
			self.person,
			has_allergies="Yes",
			allergies="Penicillin",
			needs_epinephrine="Yes",
			confirmed_by_family_on=nowdate(),
		)
		page = self.print(MAR)
		self.assertIn("Allergies: Penicillin", page)
		self.assertIn("Epinephrine", page)

	def test_off_with_the_health_center(self):
		copy = self.make_copy()
		self.set_switch("enable_health_center", 0)
		for record in (self.week, copy):
			with self.subTest(record.doctype):
				self.assertRaisesRegex(
					frappe.ValidationError, "does not use the health center", self.get_mar, record
				)

	def test_a_family_that_is_not_registered(self):
		medicine = make_medication(make_person("Omar", 9).name)
		self.assertRaisesRegex(frappe.ValidationError, "no place in a camp week", self.get_mar, medicine)


class TestHealthSheet(SheetsTestCase):
	def setUp(self):
		super().setUp()
		self.profile = make_profile(
			self.person,
			has_allergies="Yes",
			food_allergies="Peanuts",
			has_conditions="Yes",
			conditions=SECRET,
			emergency_contact_name="Ruth Carver",
			emergency_contact_phone="+1 555 234 0177",
		)

	def get_sheet(self) -> dict:
		[sheet] = self.nurse_does(get_camp_health_sheets, PROFILE, self.profile.name)["sheets"]
		return sheet

	def get_facts(self) -> dict[str, str]:
		return {
			fact["label"]: fact["value"]
			for section in self.get_sheet()["sections"]
			for fact in section["facts"]
		}

	def test_each_answer_and_each_question_without_one(self):
		facts = self.get_facts()
		self.assertEqual((facts["Conditions"], facts["Food Allergies"]), (SECRET, "Peanuts"))
		# No answer is never a No.
		self.assertEqual(facts["A Special Diet?"], "Not answered")
		self.assertNotIn("Diet", facts)
		page = self.print(HEALTH, self.profile)
		for words in (SECRET, "Not answered", "Junior Week", "The family has not finished this form"):
			with self.subTest(words):
				self.assertIn(words, page)

	def test_a_new_field_of_the_form_comes_onto_the_paper(self):
		answers = {
			field.fieldname: field.options.split("\n")[1] if field.fieldtype == "Select" else SECRET
			for field in self.profile.meta.fields
			if field.fieldtype in ("Data", "Small Text", "Select", "Phone")
			and field.fieldname not in SHOWN_APART
		}
		self.profile.update(answers).db_update()
		labels = {self.profile.meta.get_label(fieldname) for fieldname in answers}
		self.assertEqual(self.get_facts().keys(), labels)

	def test_a_file_stays_in_campit(self):
		self.profile.db_set("insurance_card", "/private/files/zebra-card.pdf")
		self.assertEqual(self.get_facts()["Insurance Card"], "On file")
		self.assertNotIn("zebra-card", self.print(HEALTH, self.profile))

	def test_nobody_who_must_not_collect_the_child_is_called(self):
		self.assertEqual(self.get_sheet()["phones"], [{"name": "Ruth Carver", "phone": "+1 555 234 0177"}])
		restrict(self.person, restricted_name="Ruth Carver", description="Tall")
		self.assertEqual(self.get_sheet()["phones"], [])
		self.assertNotIn("Ruth Carver", self.print(HEALTH, self.profile))

	def test_a_change_of_the_family_after_the_review(self):
		self.nurse_does(review, self.profile.name, "Reviewed", None, None, self.profile.reload().version)
		change_as_family(self.profile, food_allergies=None)
		page = self.print(HEALTH, self.profile)
		self.assertIn("The family changed this after the review", page)
		self.assertIn("before: Peanuts, now: nothing", page)

	def test_the_medicines_of_the_family(self):
		make_medication(self.person, medication_name="Loratadine", instructions="With <b>milk</b>")
		[medicine] = self.get_sheet()["medicines"]
		self.assertEqual((medicine.times, medicine.camp), (["Dinner"], None))
		page = self.print(HEALTH, self.profile)
		self.assertIn("Loratadine", page)
		self.assertNotIn("<b>milk</b>", page)

	def test_the_whole_camp_week_by_last_name(self):
		omar = self.make_camper("Omar")
		frappe.db.set_value("Cmp Person", omar.attendee, {"last_name": "Adams", "full_name": "Omar Adams"})
		make_profile(omar.attendee)
		# Of the counselor nobody has a health form.
		found = self.nurse_does(get_camp_health_sheets, SESSION, self.week.name)
		self.assertEqual(
			[sheet["person"].full_name for sheet in found["sheets"]], ["Omar Adams", "Anna Testfamily"]
		)
		self.assertIn("Micah Testfamily", found["without_form"])
		self.assertIn("Micah Testfamily", self.print(HEALTH))

	def test_the_form_of_someone_without_a_camp_week(self):
		profile = make_profile(make_person("Omar", 9).name, conditions=SECRET, has_conditions="Yes")
		self.assertIn(SECRET, self.print(HEALTH, profile))

	def test_the_log_says_who_printed_whom_and_nothing_else(self):
		copy = self.make_copy(medication_name=SECRET)
		for name, record in ((HEALTH, self.profile), (MAR, copy), (HEALTH, self.week), (MAR, self.week)):
			with self.subTest(name, doctype=record.doctype):
				empty_log("Access Log")
				self.assertIn(SECRET, self.print(name, record))
				[row] = get_rows("Access Log")
				self.assertEqual((row["user"], row["export_from"]), (self.nurse, record.doctype))
				self.assertEqual(
					(row["reference_document"], row["page"]), (record.name, f"Print Format: {name}")
				)
				self.assertNotIn(SECRET, frappe.as_json(row))
