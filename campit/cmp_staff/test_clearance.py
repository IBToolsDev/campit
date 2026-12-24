# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is cleared for a camp week, with dates around each edge. Whoever is not known to be cleared is not."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_years, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_staff import clearance
from campit.cmp_staff.clearance import get_check_states, get_cleared, is_cleared
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import CHECK, make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import (
	CHECK_TYPE,
	make_type,
)
from campit.cmp_staff.expiry import expire_checks
from campit.tests.people import make_household, make_person


class ClearanceTestCase(IntegrationTestCase):
	"""One required background check, a camp week that began two days ago and ends in four, and one person."""

	def setUp(self):
		frappe.db.set_value(CHECK_TYPE, {"is_active": 1}, "is_active", 0)
		self.type = make_type().name
		self.person = make_person("Micah", 25).name
		self.last_day = self.day(4)

	def day(self, days: int) -> str:
		return add_days(nowdate(), days)

	def make(self, status: str = "Cleared", days: int = -30, check_type: str | None = None, **values):
		return make_check(self.person, check_type or self.type, status, days, **values)

	def is_cleared(self, selection: str = "Cook", last_day: str | None = None) -> bool:
		return is_cleared(self.person, selection, last_day or self.last_day)

	def get_states(self, selection: str = "Cook", person: str | None = None) -> dict[str, str]:
		rows = get_check_states(person or self.person, selection, self.last_day)
		return {row.check_type: row.state for row in rows}


class TestResults(ClearanceTestCase):
	def test_nobody_is_cleared_without_a_result(self):
		self.assertFalse(self.is_cleared())
		self.make("Requested")
		self.make("Pending")
		self.assertFalse(self.is_cleared())
		self.make()
		self.assertTrue(self.is_cleared())

	def test_nobody_is_cleared_when_the_question_lacks_something(self):
		self.make()
		self.assertFalse(is_cleared(self.person, "Cook", None))
		self.assertFalse(is_cleared(None, "Cook", self.last_day))
		self.assertFalse(is_cleared("CPER-none", "Cook", self.last_day))

	def test_a_check_counts_until_the_last_day_of_the_camp_week(self):
		for days, expected in ((3, False), (4, True), (5, True)):
			with self.subTest(days):
				check = self.make(expires_on=self.day(days))
				self.assertEqual(self.is_cleared(), expected)
				self.assertTrue(self.is_cleared(last_day=self.day(1)), "It covers an earlier camp week")
				check.db_set("status", "Requested")
		self.make()
		self.assertTrue(self.is_cleared(last_day=self.day(9000)), "Without an end")

	def test_a_check_of_today_counts_in_the_running_camp_week(self):
		self.assertFalse(self.is_cleared())
		self.make(days=0)
		self.assertTrue(self.is_cleared())

	def test_the_newest_result_counts(self):
		self.make("Not Cleared", days=-20)
		self.make("Cleared", days=-30)
		self.assertFalse(self.is_cleared(), "The Cleared is older")
		self.make("Cleared", days=-10)
		self.assertTrue(self.is_cleared())
		self.make("Not Cleared", days=-9)
		self.assertFalse(self.is_cleared())

	def test_of_one_day_not_cleared_wins_in_either_order(self):
		self.make("Not Cleared")
		self.make("Cleared")
		self.make("Cleared", expires_on=self.day(400))
		self.assertFalse(self.is_cleared())
		self.assertEqual(self.get_states(), {self.type: "Call the Camp"})

	def test_a_new_request_changes_nothing_about_a_result(self):
		self.make()
		self.make("Requested")
		self.make("Pending")
		self.assertTrue(self.is_cleared())

	def test_an_expired_row_ends_an_older_check_without_an_end(self):
		self.make(days=-60)
		self.make("Expired", days=-30, expires_on=self.day(100))
		self.assertFalse(self.is_cleared())
		self.make(days=-29)
		self.assertTrue(self.is_cleared())

	def test_it_does_not_matter_whether_the_daily_job_ran(self):
		"""A day is over here, and nobody has set Expired."""
		self.make(days=-60)
		ended = self.make(days=-30, expires_on=self.day(1))
		ended.db_set("expires_on", self.day(-1))
		same_day = self.make(days=-30)
		self.assertEqual(ended.reload().status, "Cleared")
		before = (self.is_cleared(), self.is_cleared(last_day=nowdate()), self.get_states())
		self.assertEqual(before, (False, False, {self.type: "Expired"}))

		expire_checks()
		self.assertEqual((ended.reload().status, same_day.reload().status), ("Expired", "Cleared"))
		after = (self.is_cleared(), self.is_cleared(last_day=nowdate()), self.get_states())
		self.assertEqual(after, before)

	def test_the_daily_job_sets_expired_after_the_last_day(self):
		checks = {
			days: self.make(days=-30, check_type=make_type().name, expires_on=self.day(1)) for days in (-1, 0)
		}
		for days, check in checks.items():
			check.db_set("expires_on", self.day(days))
		others = [
			self.make("Not Cleared", expires_on=self.day(1)),
			self.make(),
			self.make("Requested", expires_on=self.day(1)),
		]
		for check in (others[0], others[2]):
			check.db_set("expires_on", self.day(-5))

		expire_checks()
		self.assertEqual(checks[-1].reload().status, "Expired")
		self.assertEqual(checks[0].reload().status, "Cleared", "It counts on its last day")
		self.assertEqual([check.reload().status for check in others], ["Not Cleared", "Cleared", "Requested"])


class TestWhoNeedsWhat(ClearanceTestCase):
	def test_each_required_type_must_be_done(self):
		cpr = make_type(kind="Certification", required_for="Some Positions", positions="Lifeguard").name
		self.make()
		self.assertTrue(self.is_cleared("Cook"))
		self.assertFalse(self.is_cleared("life guard"))
		self.assertEqual(self.get_states("Lifeguard"), {self.type: "Done", cpr: "Missing"})
		self.make(check_type=cpr, expires_on=self.day(3))
		self.assertFalse(self.is_cleared("Lifeguard"), "It ends before the camp week")
		self.make(check_type=cpr, days=-1, expires_on=self.day(4))
		self.assertTrue(self.is_cleared("Lifeguard"))

	def test_a_not_cleared_background_check_keeps_from_every_position(self):
		self.make()
		other = make_type(required_for="Some Positions", positions="Driver")
		self.make("Not Cleared", check_type=other.name)
		for change in ({}, {"required_for": "Not Required"}, {"is_active": 0}, {"adults_only": 1}):
			with self.subTest(change):
				other.update(change).save()
				self.assertFalse(self.is_cleared("Cook"))
				self.assertEqual(self.get_states("Cook")[other.name], "Call the Camp")
		self.make("Requested", check_type=other.name)
		self.assertEqual(self.get_states("Cook")[other.name], "Call the Camp")
		self.make(check_type=other.name, days=-1)
		self.assertTrue(self.is_cleared("Cook"))
		self.assertEqual(self.get_states("Cook"), {self.type: "Done"})

	def test_a_failed_certificate_keeps_only_from_the_positions_that_need_it(self):
		self.make()
		cpr = make_type(kind="Certification", required_for="Some Positions", positions="Lifeguard").name
		self.make("Not Cleared", check_type=cpr)
		self.assertTrue(self.is_cleared("Cook"))
		self.assertFalse(self.is_cleared("Lifeguard"))

	def test_adults_only_asks_nobody_who_is_under_age_on_the_last_day(self):
		frappe.db.set_value(CHECK_TYPE, self.type, "adults_only", 1)
		# How many days after the last day of the camp week the 18th birthday is.
		for days, is_needed in ((-9, True), (-1, True), (0, True), (1, False), (300, False)):
			with self.subTest(days):
				birthday = add_days(self.last_day, days)
				self.person = make_person("Ben", birth_date=add_years(birthday, -18)).name
				self.assertEqual(self.is_cleared(), not is_needed)
				self.assertEqual(self.get_states(), {self.type: "Missing"} if is_needed else {})

	def test_a_not_cleared_blocks_someone_under_age_too(self):
		self.person = make_person("Ben", 16).name
		for kind in ("Background Check", "Certification"):
			with self.subTest(kind):
				adults_only = make_type(kind=kind, adults_only=1).name
				frappe.db.set_value(CHECK_TYPE, self.type, "is_active", 0)
				self.assertTrue(self.is_cleared())
				self.make("Not Cleared", check_type=adults_only)
				self.assertFalse(self.is_cleared())
				frappe.db.delete(CHECK, {"person": self.person})
				frappe.db.set_value(CHECK_TYPE, adults_only, "is_active", 0)

	def test_someone_without_a_birth_date_counts_as_an_adult(self):
		frappe.db.set_value(CHECK_TYPE, self.type, "adults_only", 1)
		grown, unknown, counselor = make_person("Ruth"), make_person("Ben"), make_person("Micah", 20)
		roles = {make_person("Dan", 50).name: "Adult", unknown.name: "Child", counselor.name: "Child"}
		make_household("Testfamily", roles)
		for person in (grown, unknown, counselor):
			with self.subTest(person.first_name):
				self.assertFalse(is_cleared(person.name, "Cook", self.last_day))

	def test_a_camp_that_requires_nothing_clears_everyone_but_the_refused(self):
		frappe.db.set_value(CHECK_TYPE, self.type, "is_active", 0)
		self.assertTrue(self.is_cleared())
		self.make("Not Cleared")
		self.assertFalse(self.is_cleared())


class TestStates(ClearanceTestCase):
	def test_the_first_state_that_fits_counts(self):
		self.assertEqual(self.get_states(), {self.type: "Missing"})
		self.make(days=-90, expires_on=self.day(2))
		self.assertEqual(self.get_states(), {self.type: "Expired"}, "It ends within the camp week")
		self.make("Requested")
		self.assertEqual(self.get_states(), {self.type: "Waiting"})
		self.make("Not Cleared", days=-80)
		self.assertEqual(self.get_states(), {self.type: "Call the Camp"})
		self.make(days=-70, expires_on=self.last_day)
		self.assertEqual(self.get_states(), {self.type: "Done"})

	def test_a_state_comes_with_the_kind_and_the_last_day(self):
		last_day = self.day(2)
		self.make(expires_on=last_day)
		[row] = get_check_states(self.person, "Cook", self.last_day)
		self.assertEqual((row.kind, str(row.expires_on)), ("Background Check", last_day))
		self.assertEqual(clearance.EXPIRED, row.state)

	def test_many_are_answered_as_each_one(self):
		cpr = make_type(kind="Certification", required_for="Some Positions", positions="Lifeguard").name
		weeks = [
			make_open_session(start_date=self.day(start), end_date=self.day(end)).name
			for start, end in ((-2, 4), (10, 15))
		]
		people = [make_person(name, 25).name for name in ("Ann", "Ben", "Eve", "Dan")]
		for person in people[:3]:
			make_check(person, self.type, days=-20, expires_on=self.day(12 if person == people[1] else 90))
		make_check(people[0], cpr, days=-20)
		make_check(people[2], cpr, "Not Cleared", days=-20)
		rows = [
			frappe._dict(
				name=f"{person} {selection} {week}", attendee=person, selection=selection, event=week
			)
			for person in people
			for selection in ("Cook", "Lifeguard")
			for week in weeks
		]
		cleared = get_cleared(iter(rows))
		last_days = {week: frappe.db.get_value("Cmp Session", week, "end_date") for week in weeks}
		expected = {row.name: is_cleared(row.attendee, row.selection, last_days[row.event]) for row in rows}
		self.assertEqual(cleared, expected)
		self.assertEqual(sum(cleared.values()), 7)
		unknown = frappe._dict(name="x", attendee=people[0], selection="Cook", event="CSES-none")
		self.assertEqual(get_cleared([unknown]), {"x": False})
		self.assertEqual(get_cleared([]), {})
