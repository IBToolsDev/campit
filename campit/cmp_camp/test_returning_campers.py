# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many campers of a season came back, by camp week and by grade, and the total in which each counts once."""

import frappe
from frappe.desk.query_report import run

from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.clock import at
from campit.tests.people import make_person, make_user

REPORT = "Camp Returning Campers"


class TestReturningCampers(SeasonTestCase):
	"""The season 2027 with Junior Week, Teen Week and a retreat, read in August 2028 after the next season."""

	def setUp(self):
		super().setUp()
		self.office = make_user("Camp Office")
		self.enterContext(at("2028-08-20 12:00:00"))
		self.retreat = self.make_week("2026-10-09", "Retreat", title="Fall Retreat")
		self.junior = self.make_week("2027-07-04", title="Junior Week")
		self.teen = self.make_week("2027-07-11", title="Teen Week")
		self.anna, self.ben, self.clara, self.dan = (
			make_person(name, 10, graduation_year=year)
			for name, year in (("Anna", 2036), ("Ben", 2036), ("Clara", 2030), ("Dan", None))
		)

	def read(self, user: str | None = None, **filters) -> dict:
		with self.set_user(user or self.office):
			return run(REPORT, filters={"season": "2026-09-01", **filters})

	def get_rows(self, **filters) -> list[tuple]:
		return [
			(row["row"], row["came"], row["back"], row["rate"] and round(row["rate"]))
			for row in self.read(**filters)["result"]
		]

	def fill(self) -> None:
		"""Anna was at two camp weeks and at the retreat. Ben cancelled, and Clara waited."""
		for person, week in (
			(self.anna, self.junior),
			(self.anna, self.teen),
			(self.anna, self.retreat),
			(self.ben, self.junior),
			(self.clara, self.teen),
			(self.dan, self.junior),
		):
			self.register(person, week)
		self.register(make_person("Levi", 10), self.junior, "Cancelled")
		self.register(make_person("Joash", 10), self.junior, "Waitlisted")
		self.register(make_person("Micah", 30), self.junior, selection="Counselor")

	def test_a_camper_counts_once_in_each_row_and_in_the_total(self):
		self.fill()
		following = self.make_week("2028-07-09", title="Junior Week 2")
		self.register(self.anna, following)
		self.register(self.ben, following, "Cancelled")
		self.register(self.clara, following, "Pending")
		self.assertEqual(
			self.get_rows(),
			[
				# She came to camp again. No retreat came after this one.
				("Fall Retreat", 1, None, None),
				("Junior Week", 3, 1, 33),
				("Teen Week", 2, 1, 50),
				("Total", 4, 1, 25),
			],
		)
		report = self.read()
		labels = [column["label"] for column in report["columns"]]
		self.assertEqual(labels, ["Camp Week", "Came", "Came Back", "Rate"])
		self.assertEqual(
			report["message"],
			"Came back in 2028 so far. Where a number is missing, no camp week of that kind came after this season yet.",
		)
		self.register(self.dan, self.make_week("2027-10-08", "Retreat"))
		self.assertEqual(self.get_rows()[0], ("Fall Retreat", 1, 0, 0))
		self.assertEqual(self.read()["message"], "Came back in 2027/2028.")

	def test_a_retreat_says_nothing_about_the_summer_camp(self):
		"""In the autumn, before anybody made the next summer, and after a year without one."""
		self.register(self.anna, self.junior)
		self.register(self.ben, self.junior)
		retreat = self.make_week("2027-10-08", "Retreat")
		self.register(self.anna, retreat)
		self.assertEqual(self.get_rows(), [("Junior Week", 2, None, None), ("Total", 2, None, None)])
		no_camp = "There is no camp week of the same kind after this season yet."
		self.assertEqual(self.read()["message"], no_camp)

		self.register(self.clara, self.retreat)
		self.register(self.clara, retreat)
		self.register(self.ben, self.make_week("2029-07-01"))
		self.assertEqual(self.get_rows()[-1], ("Total", 3, 2, 67))
		self.assertEqual(self.read()["message"], "Came back in 2027 and 2029 so far.")

	def test_a_row_with_somebody_who_could_not_come_back_yet_has_no_rate(self):
		"""In October 2027: the next retreat is over, and nobody has made the next summer."""
		dana = make_person("Dana", 10, graduation_year=2036)
		for person, week in ((self.anna, self.retreat), (self.clara, self.retreat), (dana, self.junior)):
			self.register(person, week)
		self.register(self.anna, self.make_week("2027-10-08", "Retreat"))
		self.assertEqual(
			self.get_rows(),
			[("Fall Retreat", 2, 1, 50), ("Junior Week", 1, None, None), ("Total", 3, 1, None)],
		)
		self.register(make_person("Joel", 10, graduation_year=2035), self.retreat)
		self.assertEqual(
			self.get_rows(by="Grade"),
			[
				("Grade 3", 1, 1, 100),
				# Joel at the retreat, and Dana in the summer.
				("Grade 4", 2, 0, None),
				("Grade 9", 1, 0, 0),
				("Total", 4, 1, None),
			],
		)

	def test_by_grade_it_is_the_grade_at_that_camp_week(self):
		self.fill()
		self.register(self.clara, self.make_week("2028-07-09"))
		self.assertEqual(
			self.get_rows(by="Grade"),
			[
				# Anna at the retreat in October.
				("Grade 3", 1, None, None),
				("Grade 4", 2, 0, 0),
				("Grade 10", 1, 1, 100),
				("Not Known", 1, 0, 0),
				("Total", 4, 1, 25),
			],
		)
		self.assertEqual(self.read(by="Grade")["columns"][0]["label"], "Grade")

	def test_who_is_on_the_staff_now_came_back(self):
		self.fill()
		self.register(self.clara, self.make_week("2028-07-09"), selection="Counselor")
		self.assertEqual(self.get_rows()[-1], ("Total", 4, 1, 25))

	def test_a_year_without_camp_does_not_count(self):
		self.fill()
		self.register(self.ben, self.make_week("2030-07-07"))
		self.assertEqual(self.get_rows()[-1], ("Total", 4, 1, 25))
		self.assertRegex(self.read()["message"], r"^Came back in 2030 so far\.")

	def test_the_newest_season_says_so_far(self):
		self.register(self.anna, self.junior)
		for day, message in (
			(None, "There is no camp week of the same kind after this season yet."),
			# It ends on 21 August.
			("2028-08-16", "Came back in 2028 so far."),
			("2028-08-14", "Came back in 2028."),
		):
			with self.subTest(day):
				frappe.db.delete("Cmp Session", {"start_date": (">", "2028-01-01")})
				if day:
					self.make_week(day)
				self.assertEqual(self.read()["message"], message)

	def test_without_a_filter_it_is_the_newest_season_with_a_camp_week_that_is_over(self):
		self.fill()
		self.make_week("2028-08-18")
		self.assertEqual(self.get_rows(season=None)[-1][1], 4)
		self.make_week("2028-08-10")
		self.assertEqual(self.read(season=None)["result"], [])

	def test_a_camp_without_a_season(self):
		self.clear()
		report = self.read(season=None)
		self.assertEqual((report["result"], report["message"]), ([], "No camp week is over yet."))
		self.assertEqual(self.read()["result"], [])

	def test_it_names_nobody_and_opens_for_a_camp_manager_only(self):
		self.fill()
		for by in ("Camp Week", "Grade"):
			text = frappe.as_json(self.read(by=by))
			for word in ("Anna", "Testfamily", self.anna.name):
				self.assertNotIn(word, text)
		users = {"a guest": "Guest", "a parent": make_user("Camp Family")}
		for role in {*APP_ROLES, *DESK_ROLES} - {"Camp Manager"}:
			users[role] = make_user("Camp Family")
			frappe.get_doc("User", users[role]).add_roles(role)
		for who, user in users.items():
			with self.subTest(who):
				self.assertRaises(frappe.PermissionError, self.read, user)
