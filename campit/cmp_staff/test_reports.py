# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office reads about the staff checks of a camp week: in Add Staff, in Camp Staff Clearance and on its card."""

import frappe
from frappe.desk.query_report import run
from frappe.utils import add_days, format_date, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.required_forms import add_response
from campit.cmp_staff.clearance import is_cleared
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import (
	CHECK_TYPE,
	make_type,
)
from campit.cmp_staff.reports import get_not_cleared_card
from campit.cmp_staff.test_staff_readiness import ReadinessTestCase
from campit.tests.people import make_person, make_user


class TestAddStaffSays(ReadinessTestCase):
	def setUp(self):
		super().setUp()
		self.peter = make_person("Peter", 40)

	def test_what_the_position_needs(self):
		adults = make_type(adults_only=1, required_for="Some Positions", positions="Cook").name
		found = self.ask(self.peter, self.week, selection="Cook")
		self.assertIn(f"{adults} (adults only)", found["needs"])
		self.assertIn(self.type, found["needs"])
		self.assertEqual(self.ask(self.peter, self.week)["needs"], f"Counselor needs: {self.type}.")
		frappe.db.set_value(CHECK_TYPE, {"is_active": 1}, "is_active", 0)
		self.assertEqual(self.ask(self.peter, self.week)["needs"], "Counselor needs no staff check.")

	def test_what_the_person_lacks_and_in_which_camp_week(self):
		later = self.make_staff_week("Canoe Trip", 60)
		self.assertEqual(self.ask(self.peter, self.week, later)["notes"], [f"Peter, {self.type}: Missing."])
		day = add_days(nowdate(), 40)
		make_check(self.peter.name, self.type, days=-9, expires_on=day)
		self.assertEqual(
			self.ask(self.peter, self.week, later)["notes"],
			[f"Peter, {self.type}: Ends too early ({format_date(day)}) for Canoe Trip."],
		)
		self.assertEqual(self.ask(self.peter, self.week)["notes"], [])
		make_check(self.peter.name, self.type, "Not Cleared", -1)
		found = self.ask(self.peter, self.week)
		self.assertEqual((found["notes"], found["refusals"]), ([f"Peter, {self.type}: Not Cleared."], []))
		self.assertEqual(len(self.add(self.peter, self.week)), 1, "It stops nothing")

	def test_the_newest_application_that_is_not_hired(self):
		make_check(self.peter.name, self.type)
		line = "The newest application of Peter is Not Hired."
		for stage, days, expected in (("Not Hired", 400, [line]), ("Applied", 0, [])):
			response = frappe.get_doc(
				{
					"doctype": "Cmp Form Response",
					"kind": "Application",
					"person": self.peter.name,
					"stage": stage,
				}
			)
			response.set_new_name()
			response.db_insert()
			frappe.db.set_value(
				"Cmp Form Response",
				response.name,
				"creation",
				add_days(nowdate(), -days),
				update_modified=False,
			)
			with self.subTest(stage):
				self.assertEqual(self.ask(self.peter, self.week)["notes"], expected)


class TestReport(ReadinessTestCase):
	def read(self, **filters) -> list[dict]:
		with self.set_user(self.manager):
			return run("Camp Staff Clearance", filters={"session": self.week.name, **filters})["result"]

	def count(self) -> int:
		return self.call(self.manager, get_not_cleared_card)["value"]

	def test_cleared_is_what_is_cleared_says(self):
		peter = make_person("Peter", 40)
		[other] = self.add(peter, self.week, selection="Cook")
		make_registration(self.week, self.anna, selection="Camper")
		waiver = make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		self.check()
		add_response(waiver, self.get(self.place))
		make_check(peter.name, self.type, "Not Cleared", -1)
		rows = {row["registration"]: row for row in self.read()}
		self.assertEqual(rows.keys(), {self.place, other})
		for name, cleared, missing in ((self.place, "Yes", ""), (other, "No", waiver.title)):
			row = rows[name]
			with self.subTest(name):
				self.assertEqual((row["is_cleared"], row["missing"]), (cleared, missing))
				self.assertEqual(
					is_cleared(row["attendee"], row["selection"], self.week.end_date), cleared == "Yes"
				)
		self.assertIn("Not Cleared", rows[other].values())
		self.assertEqual([row["registration"] for row in self.read(only_not_cleared=1)], [other])

	def test_a_missing_form_is_no_missing_check(self):
		make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		self.check()
		[row] = self.read()
		self.assertEqual((row["is_cleared"], row["missing"]), ("Yes", "Staff Agreement"))

	def test_the_card_counts_people(self):
		before = self.count()
		self.add(self.micah, self.make_staff_week("Canoe Trip", 60))
		self.assertEqual(self.count(), before, "He is not cleared for two camp weeks")
		self.check()
		self.assertEqual(self.count(), before - 1)
		card = self.call(self.manager, get_not_cleared_card)
		self.assertEqual(
			(card["route"][1], card["route_options"]), ("Camp Staff Clearance", {"only_not_cleared": 1})
		)

	def test_nobody_else_reads_it(self):
		for profile in ("Camp Treasurer", "Camp Nurse", "Camp Counselor", "Camp Family"):
			user = make_user(profile)
			with self.subTest(profile):
				self.assertRaises(frappe.PermissionError, self.call, user, get_not_cleared_card)
				self.assertRaises(frappe.PermissionError, self.call, user, run, "Camp Staff Clearance")
