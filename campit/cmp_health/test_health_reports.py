# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The four reports of the health center and its number cards: what stands in them, and who opens one."""

from io import BytesIO

import frappe
from frappe.desk.query_report import run
from frappe.model.document import Document
from openpyxl import load_workbook

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_health.as_needed import record_as_needed
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.med_pass import correct_dose
from campit.cmp_health.passes import get_missed
from campit.cmp_health.reports import download_report, get_in_health_center_card, get_missed_card
from campit.cmp_health.test_med_pass import MedPassTestCase
from campit.cmp_health.visits import save_visit
from campit.tests.clock import at
from campit.tests.logs import empty_log, get_rows
from campit.tests.people import make_person, make_user

LOG, ALLERGIES = "Camp Health Log", "Camp Allergies by Cabin"
PASSES, MISSED = "Camp Medications by Pass Time", "Camp Missed Doses"
# These go with the switch, and the allergies stay.
SWITCHED = (LOG, PASSES, MISSED)
SECRET = "Zebrafish"


class HealthReportTestCase(MedPassTestCase):
	def run_report(self, name: str, **filters) -> list[dict]:
		return self.nurse_does(run, name, filters={"session": self.week.name, **filters})["result"]

	def visit(self, registration: Document | None = None, **values) -> str:
		person = (registration or self.anna).attendee
		values = {"complaint": SECRET, **values}
		return self.nurse_does(save_visit, None, person, values, frappe.generate_hash(length=20), None)

	def settle(self, copy: Document, pass_time: str, days: int = 0, **values) -> None:
		"""Correct the last row about a dose of *copy*."""
		filters = {"medication": copy.name, "dose_date": self.day(days), "pass_time": pass_time}
		dose = frappe.get_last_doc("Cmp Medication Dose", filters, order_by="creation desc").name
		self.nurse_does(correct_dose, dose, correction_reason="Found the paper", **values)


class TestMissedDoses(HealthReportTestCase):
	def setUp(self):
		super().setUp()
		self.stay = self.arrive(days=-1)
		self.copy = self.make_copy(
			first_dose_on=self.moment("08:00", -1), at_breakfast=1, at_lunch=1, medication_name=SECRET
		)

	def test_a_late_dose_and_a_missed_one_and_none_that_the_nurse_settled(self):
		with at(self.moment("08:10", -1)):
			self.record(self.copy, "Breakfast", -1)
		with at(self.moment("19:30", -1)):
			# The job writes lunch as Missed, and dinner is later than an hour and has no row yet.
			self.run_job()
		with at(self.moment("08:30")):
			rows = self.run_report(MISSED)
			self.assertEqual(
				[(str(row["day"]), row["pass_time"], row["time"], row["status"]) for row in rows],
				[
					(self.day(-1), "Dinner", "18:00", "Nobody recorded it"),
					(self.day(-1), "Lunch", "12:00", "Missed"),
				],
			)
			self.assertEqual((rows[0]["medicine"], rows[0]["record"]), (SECRET, None))
			self.assertEqual(self.nurse_does(get_missed_card)["value"], self.count_all())

			self.settle(self.copy, "Lunch", -1, status="Given", given_on=str(self.moment("12:15", -1)))
			self.assertEqual([row["pass_time"] for row in self.run_report(MISSED)], ["Dinner"])
			self.settle(self.copy, "Lunch", -1, status="Missed", given_on=None)
			[_dinner, lunch] = self.run_report(MISSED)
			self.assertEqual((lunch["status"], lunch["why"]), ("Missed", "Found the paper"))

	def count_all(self) -> int:
		"""The site can have other camp weeks."""
		return len(get_missed(self.moment("00:00", -1), self.moment("08:30")))

	def test_the_days_and_the_camp_week_that_are_chosen(self):
		with at(self.moment("20:00")):
			self.assertEqual(len(self.run_report(MISSED)), 6)
			self.assertEqual(len(self.run_report(MISSED, from_date=self.day(0))), 3)
			self.assertEqual(len(self.run_report(MISSED, to_date=self.day(-1))), 3)
			card = self.nurse_does(get_missed_card)
			self.assertEqual(card["route_options"], {"from_date": self.day(-1)})
		self.release(self.stay, "20:00")
		with at(self.moment("20:00", 8)):
			ours = {row["person"] for row in self.run_report(MISSED, session=None)}
			self.assertNotIn(self.person, ours, "Nobody has to act on it any more")


class TestMedicationsByPassTime(HealthReportTestCase):
	def setUp(self):
		super().setUp()
		self.ben = self.make_camper("Ben")
		self.anna.db_set("cabin", make_cabin(room_name=f"Wolf {self.key}").name)
		self.ben.db_set("cabin", make_cabin(room_name=f"Elk {self.key}").name)

	def read(self) -> list[tuple]:
		return [
			(row["pass_time"], row["person"], row["medicine"], row["status"])
			for row in self.run_report(PASSES)
		]

	def test_pass_by_pass_and_cabin_by_cabin(self):
		self.make_copy(at_breakfast=1, medication_name="Iron", count=7.5)
		self.make_copy(self.ben, at_dinner=0, at_breakfast=1, medication_name="Zinc")
		self.make_copy(at_dinner=0, other_time="10:30", medication_name="Salt")
		self.make_copy(at_dinner=0, is_prn=1, prn_instructions="Hives", medication_name="Cream")
		self.make_copy(at_dinner=1, self_carry=1, medication_name="Inhaler")
		anna, ben = self.person, self.ben.attendee
		self.assertEqual(
			self.read(),
			[
				("Breakfast", ben, "Zinc", "Accepted"),
				("Breakfast", anna, "Iron", "Accepted"),
				("10:30", anna, "Salt", "Accepted"),
				("Dinner", anna, "Iron", "Accepted"),
				("Only When Needed", anna, "Cream", "Accepted"),
				("Carries It Themselves", anna, "Inhaler", "Accepted"),
			],
		)
		self.assertEqual([row["count_left"] for row in self.run_report(PASSES)][:2], [None, "7.5"])

	def test_what_nobody_accepted_yet_is_there_and_what_is_over_is_not(self):
		row = make_medication(self.person, medication_name="Iron")
		self.assertEqual(self.read(), [("Dinner", self.person, "Iron", "Not accepted yet")])
		copy = self.make_copy(family_medication=row.name, medication_name="Iron", status="Refused")
		self.assertEqual(self.read(), [])
		for status in ("Stopped", "Returned"):
			copy.db_set("status", status)
			self.assertEqual(self.read(), [])

	def test_at_a_day_camp_only_the_passes_within_its_hours(self):
		hours = {"session_type": "Day Camp Week", "start_time": "08:30", "end_time": "16:00"}
		self.week = self.make_running_week("Day Camp", 0, 4, **hours)
		omar = self.make_camper("Omar", self.week)
		self.make_copy(omar, at_breakfast=1, at_lunch=1, at_dinner=1)
		self.assertEqual([row[0] for row in self.read()], ["Lunch"])


class TestAllergiesByCabin(HealthReportTestCase):
	def test_who_has_one_and_of_whom_nobody_knows(self):
		campers = {name: self.make_camper(name) for name in ("Ben", "Eva", "Ida", "Omar")}
		done = {"confirmed_by_family_on": self.day(0)}
		make_profile(self.person, has_allergies="No", **done)
		make_profile(
			campers["Ben"].attendee,
			has_allergies="Yes",
			food_allergies="Peanuts",
			allergy_severity="Severe",
			needs_epinephrine="Yes",
			conditions=SECRET,
			**done,
		)
		make_profile(campers["Eva"].attendee, has_allergies="No", diet="Vegetarian", **done)
		make_profile(campers["Ida"].attendee, has_allergies="Yes", **done)
		cabin = make_cabin().name
		campers["Eva"].db_set("cabin", cabin)

		rows = self.run_report(ALLERGIES)
		self.assertNotIn(SECRET, frappe.as_json(rows))
		shown = ("cabin", "epinephrine", "severity", "allergies", "food_allergies", "diet", "health_form")
		found = {row["person"]: tuple(row[field] for field in shown) for row in rows}
		self.assertEqual(rows[0]["cabin"], cabin, "Those without a cabin come last")
		# Somebody of the other tests is there too.
		found = {camper: found.get(place.attendee) for camper, place in campers.items()}
		self.assertNotIn(self.person, [row["person"] for row in rows])
		self.assertEqual(
			found,
			{
				"Eva": (cabin, None, None, None, None, "Vegetarian", "Finished"),
				"Ben": (None, "Yes", "Severe", None, "Peanuts", None, "Finished"),
				"Ida": (
					None,
					"Not answered",
					None,
					"The family did not say which.",
					None,
					None,
					"Finished",
				),
				"Omar": (
					None,
					None,
					None,
					"Allergies not known",
					None,
					None,
					"Not finished",
				),
			},
		)

	def test_a_warning_that_the_family_took_away_stays_until_the_nurse_reads_it(self):
		profile = make_profile(
			self.person,
			has_allergies="Yes",
			allergies="Bee stings",
			needs_epinephrine="Yes",
			confirmed_by_family_on=self.day(0),
		)
		reviewed = {"allergies": "Bee stings", "food_allergies": None, "allergy_severity": None}
		reviewed |= {"needs_epinephrine": "Yes", "diet": None}
		profile.db_set(
			{
				"reviewed_facts": frappe.as_json(reviewed),
				"has_allergies": "No",
				"allergies": None,
				"needs_epinephrine": None,
			}
		)
		[row] = [row for row in self.run_report(ALLERGIES) if row["person"] == self.person]
		self.assertEqual(row["allergies"], "Before the family changed it: Bee stings")
		self.assertEqual(row["epinephrine"], "Before the family changed it: Yes")


class TestHealthLog(HealthReportTestCase):
	def setUp(self):
		super().setUp()
		self.arrive()
		with at(self.moment("10:00")):
			values = {"assessment": "A small cut", "treatment": "Cleaned", "outcome": "Returned to Activity"}
			self.closed = self.visit(**values, parent_contacted=1, parent_contact_notes="Told his mother")
			copy = self.make_copy(at_breakfast=1, medication_name="Iron")
			self.record(copy, "Breakfast", given_on=str(self.moment("08:20")))
			self.settle(copy, "Breakfast", status="Held", given_on=None)
		self.copy = copy

	def test_visits_and_doses_with_the_last_word_about_each(self):
		with at(self.moment("10:30")):
			[visit, dose] = self.run_report(LOG)
			self.assertEqual(
				(visit["kind"], visit["what"], visit["details"], visit["treatment"], visit["outcome"]),
				("Visit", SECRET, "A small cut", "Cleaned", "Returned to Activity"),
			)
			self.assertEqual(visit["parent_called"], "Yes; Told his mother")
			self.assertEqual((visit["record_type"], visit["record"]), ("Cmp Health Visit", self.closed))
			self.assertEqual(
				(dose["kind"], dose["what"], dose["outcome"]), ("Dose", "Iron, 1 tablet", "Held")
			)
			self.assertEqual(dose["details"], "Corrected: Found the paper")
			self.assertEqual({visit["recorded_by"], dose["recorded_by"]}, {"Phoebe Testfamily"})

			for show, kinds in (("Visits", ["Visit"]), ("Doses", ["Dose"])):
				self.assertEqual([row["kind"] for row in self.run_report(LOG, show=show)], kinds)

	def test_the_days_that_are_chosen(self):
		with at(self.moment("10:30")):
			self.assertEqual(len(self.run_report(LOG, from_date=self.day(0), to_date=self.day(0))), 2)
			self.assertEqual(self.run_report(LOG, from_date=self.day(1)), [])
			self.assertEqual(self.run_report(LOG, to_date=self.day(-1)), [])

	def test_a_dose_that_only_the_job_wrote_down_names_nobody(self):
		with at(self.moment("07:00", 1)):
			self.run_job()
			[dose] = [row for row in self.run_report(LOG) if row["outcome"] == "Missed"]
		self.assertEqual(dose["recorded_by"], "Campit")

	def test_a_dose_that_somebody_needed_says_why(self):
		with at(self.moment("10:30")):
			copy = self.make_copy(at_dinner=0, is_prn=1, prn_instructions="Hives", medication_name="Cream")
			self.nurse_does(
				record_as_needed, self.person, "Hives", self.key, medication=copy.name, parent_called=True
			)
			row = self.run_report(LOG, show="Doses")[0]
		shown = ("what", "details", "outcome", "parent_called")
		self.assertEqual([row[field] for field in shown], ["Cream, 1 tablet", "Hives", "Given", "Yes"])


class TestWhoOpensThem(HealthReportTestCase):
	def test_nobody_but_camp_health(self):
		managers = [make_user("Camp Office"), self.users["Director"]]
		for user in (*managers, make_user("Camp Treasurer"), make_user("Camp Counselor"), self.users["Gate"]):
			for report in (LOG, ALLERGIES, PASSES, MISSED):
				with self.subTest(frappe.get_roles(user), report=report):
					for method, given in ((run, {}), (download_report, frappe.as_json({}))):
						self.assertRaises(frappe.PermissionError, self.call, user, method, report, given)
			for card in (get_in_health_center_card, get_missed_card):
				self.assertRaises(frappe.PermissionError, self.call, user, card)

	def test_a_health_center_that_is_off_keeps_the_allergies_alone(self):
		self.set_switch("enable_health_center", 0)
		for report in SWITCHED:
			with self.subTest(report):
				for method, given in ((run, {}), (download_report, frappe.as_json({}))):
					self.refuse("does not use the health center", method, report, given)
		for card in (get_in_health_center_card, get_missed_card):
			self.refuse("does not use the health center", card)
		self.assertIn(self.person, [row["person"] for row in self.run_report(ALLERGIES)])

	def test_a_download_is_written_down_once_and_without_a_value(self):
		self.arrive()
		with at(self.moment("10:00")):
			self.visit()
			empty_log("Access Log")
			filters = {"session": self.week.name, "show": "Visits"}
			self.nurse_does(download_report, LOG, frappe.as_json(filters))
		self.addCleanup(frappe.local.response.clear)
		header, row = load_workbook(BytesIO(frappe.local.response.filecontent)).active.values
		self.assertEqual((header[1], row[1], row[4]), ("Name", "Anna Testfamily", SECRET))
		[log] = get_rows("Access Log")
		self.assertEqual((log.user, log.report_name, log.export_from), (self.nurse, LOG, "Cmp Health Visit"))
		self.assertEqual(frappe.parse_json(log.filters), filters)
		self.assertNotIn(SECRET, frappe.as_json(log))

	def test_the_card_counts_who_is_with_the_nurse_and_names_nobody(self):
		with at(self.moment("10:00")):
			before = self.nurse_does(get_in_health_center_card)["value"]
			self.visit()
			self.assertEqual(self.nurse_does(get_in_health_center_card)["value"], before, "Not at camp yet")
			self.arrive()
			card = self.nurse_does(get_in_health_center_card)
		self.assertEqual(card["value"], before + 1)
		self.assertIn(self.week.name, card["route_options"]["event"][1])
		self.assertNotIn(self.person, frappe.as_json(card))
