# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Copy Season: the new dates and titles, what comes along, and a second tap."""

from functools import partial

import frappe
from frappe import client
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_camp.copy_season import copy_season, get_new_title, get_season_to_copy
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import make_session
from campit.cmp_camp.required_forms import get_needed_forms
from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user


class CopyTestCase(SeasonTestCase):
	def make(self, day: str, days: int = 5, **values):
		"""A camp week from *day* that is over *days* days later."""
		return make_session(start_date=day, end_date=add_days(day, days), **values).insert()

	def copy(self, *weeks, first_day: str | None = None) -> list:
		"""Tap Copy Season as the dialog shows it, for the season of *weeks* and for them alone. Returns the copies."""
		names = [week.name for week in weeks]
		offer = get_season_to_copy(str(weeks[0].start_date), first_day)
		copies = copy_season(str(offer["season"]), names, str(offer["first_day"]))
		return [frappe.get_doc("Cmp Session", name) for name in copies]

	def get_days(self, weeks: list) -> list[str]:
		return [str(week.start_date) for week in weeks]

	def get_offered(self, **values) -> list[tuple]:
		"""(title, first day, whether it has a copy) of each camp week in the dialog."""
		return [
			(row["new_title"], str(row["start_date"]), bool(row["copy"]))
			for row in get_season_to_copy(**values)["sessions"]
		]


class TestNewDates(CopyTestCase):
	def test_ten_day_camp_weeks_keep_their_weekday_and_their_distance(self):
		weeks = [
			self.make(add_days("2027-06-07", 7 * number), 4, session_type="Day Camp Week")
			for number in range(10)
		]
		with at("2027-09-10 12:00:00"):
			copies = self.copy(*weeks)

		self.assertEqual(self.get_days(copies), [add_days("2028-06-05", 7 * n) for n in range(10)])
		self.assertEqual([copy.copied_from for copy in copies], [week.name for week in weeks])
		for copy in copies:
			self.assertEqual((copy.start_date.weekday(), (copy.end_date - copy.start_date).days), (0, 4))

	def test_five_copies_in_a_row_stay_near_the_first_date(self):
		for first_dates, most in (
			# Over a leap year, on each weekday.
			*((["2026-06-14", "2026-07-26"], 3), (["2027-06-15", "2027-08-03"], 3)),
			*((["2026-02-28"], 3), (["2028-02-29"], 3), (["2025-12-31"], 3)),
			# 29 February 2028 is between the two.
			*((["2026-01-03", "2026-07-08"], 4), (["2028-01-02", "2028-07-02"], 4)),
		):
			self.clear()
			weeks = [self.make(day) for day in first_dates]
			for year in range(1, 6):
				with at(f"{weeks[-1].end_date} 12:00:00"):
					weeks = self.copy(*weeks)
				for week, first in zip(weeks, first_dates, strict=True):
					day = getdate(first)
					with self.subTest(first=first, year=year):
						off = week.start_date - getdate(add_years(day, year))
						self.assertLessEqual(abs(off.days), most)
						self.assertEqual(week.start_date.weekday(), day.weekday())

	def test_a_week_of_a_later_year_never_meets_another_one(self):
		weeks = [self.make("2026-06-14")]
		for _year in (2027, 2028):
			with at(f"{weeks[0].end_date} 12:00:00"):
				weeks = self.copy(*weeks)
		self.assertEqual(self.get_days(weeks), ["2028-06-11"])
		weeks.append(self.make("2028-06-18"))
		with at("2028-07-01 12:00:00"):
			weeks = self.copy(*weeks)
		self.assertEqual(self.get_days(weeks), ["2029-06-10", "2029-06-17"])

	def test_a_camp_that_skipped_a_year_goes_on_with_the_next_one(self):
		week = self.make("2025-07-06")
		for today, day in (
			("2025-08-10", "2026-07-05"),
			("2026-07-04", "2026-07-05"),
			("2026-07-05", "2027-07-04"),
			("2027-01-14", "2027-07-04"),
			("2027-08-01", "2028-07-09"),
		):
			with self.subTest(today), at(f"{today} 12:00:00"):
				self.assertEqual(str(get_season_to_copy("2025-07-06")["first_day"]), day)

		with at("2027-01-14 12:00:00"):
			[copy] = self.copy(week)
		# The step over two years counts as two copies, so the third year is near 6 July too.
		with at("2027-08-14 12:00:00"):
			self.assertEqual(self.get_days(self.copy(copy)), ["2028-07-09"])

	def test_a_retreat_whose_day_is_over_does_not_skip_a_summer(self):
		self.make("2026-10-09", 2, title="Fall Retreat 2026", session_type="Retreat")
		self.make("2027-07-04", title="Summer 2027")
		for today, is_past in (("2027-09-20", False), ("2027-10-08", False), ("2028-01-20", True)):
			with self.subTest(today), at(f"{today} 12:00:00"):
				offer = get_season_to_copy()
				self.assertEqual(str(offer["season"]), "2026-09-01")
				self.assertEqual(
					[(row["new_title"], str(row["start_date"]), row["is_past"]) for row in offer["sessions"]],
					[("Fall Retreat 2027", "2027-10-08", is_past), ("Summer 2028", "2028-07-02", False)],
				)

	def test_a_winter_camp_that_began_does_not_hide_the_summer(self):
		self.make("2026-12-28", 4, title="Winter Camp 2026")
		summer = self.make("2027-07-04", title="Summer 2027")
		self.make("2027-12-29", 4, title="Snow Camp")
		with at("2028-01-10 12:00:00"):
			self.assertEqual(
				self.get_offered(),
				[("Winter Camp 2027", "2027-12-27", False), ("Summer 2028", "2028-07-02", False)],
			)
			self.copy(summer)
			# A second look shows the copies, and not the winter camp once more.
			self.assertEqual([is_copied for _title, _day, is_copied in self.get_offered()], [False, True])
		# After the next summer it is that one's turn.
		with at("2028-07-10 12:00:00"):
			self.assertEqual(str(get_season_to_copy()["season"]), "2027-09-01")

	def test_a_camp_week_that_the_office_did_not_copy_does_not_hold_the_season_back(self):
		weeks = [
			self.make(day, title=title)
			for day, title in (
				("2027-07-04", "Week 1"),
				("2027-07-11", "Week 2"),
				("2027-08-08", "Late Week"),
			)
		]
		with at("2027-09-10 12:00:00"):
			self.copy(*weeks[:2])
			self.assertIn(("Late Week", "2028-08-06", False), self.get_offered())
		with at("2028-07-20 12:00:00"):
			self.assertEqual(
				self.get_offered(), [("Week 1", "2029-07-01", False), ("Week 2", "2029-07-08", False)]
			)

	def test_a_camp_that_was_never_copied_opens_with_the_newest_season(self):
		for day in ("2025-07-06", "2026-07-05", "2027-07-04"):
			self.make(day, title="Junior Week")
		with at("2027-08-10 12:00:00"):
			self.assertEqual(self.get_offered(), [("Junior Week", "2028-07-02", False)])

	def test_a_week_that_the_office_moved_starts_anew(self):
		week = self.make("2026-07-05")
		with at("2026-08-10 12:00:00"):
			[copy] = self.copy(week)
		copy.reload().update({"start_date": "2027-07-08", "end_date": "2027-07-13"}).save()
		with at("2027-08-10 12:00:00"):
			self.assertEqual(self.get_days(self.copy(copy)), ["2028-07-06"])

	def test_a_first_day_that_the_office_types_moves_them_all(self):
		weeks = [self.make("2026-06-14"), self.make("2026-07-05"), self.make("2026-08-02")]
		with at("2026-08-10 12:00:00"):
			offer = get_season_to_copy("2026-06-14", "2027-06-21")
			self.assertEqual(str(offer["first_day"]), "2027-06-21")
			first, last = self.copy(weeks[0], weeks[2], first_day="2027-06-21")
			self.assertEqual(self.get_days([first, last]), ["2027-06-21", "2027-08-09"])

			# The one that is copied later still fits between them.
			with at("2026-09-10 12:00:00"):
				self.assertEqual(self.get_days(self.copy(weeks[1])), ["2027-07-12"])

	def test_a_first_day_that_is_not_later_is_refused(self):
		week = self.make("2026-06-14")
		for day in ("2026-06-14", "2025-06-15"):
			for call in (
				partial(get_season_to_copy, "2026-06-14", day),
				partial(copy_season, "2026-06-14", [week.name], day),
			):
				with self.subTest(day), self.assertRaisesRegex(frappe.ValidationError, "Choose a first day"):
					call()

	def test_a_season_over_new_year(self):
		week = self.make("2027-01-01", 2, title="New Year Camp 2027")
		with at("2027-02-10 12:00:00"):
			[copy] = self.copy(week)
		self.assertEqual((str(copy.start_date), copy.title), ("2027-12-31", "New Year Camp 2028"))

	def test_a_copy_that_falls_into_the_same_season(self):
		first, summer = self.make("2026-09-01", title="Family Days"), self.make("2027-07-04", title="Juniors")
		with at("2027-08-01 12:00:00"):
			[copy] = self.copy(first)
			self.assertEqual(str(copy.start_date), "2027-08-31")
			# The dialog shows it as the copy, and never offers to copy it with the others.
			self.assertEqual(
				self.get_offered(season="2026-09-01"),
				[("Family Days", "2027-08-31", True), ("Juniors", "2028-07-02", False)],
			)
			with self.assertRaisesRegex(frappe.ValidationError, "Choose camp weeks of this season"):
				copy_season("2026-09-01", [copy.name], "2027-08-31")
			self.assertEqual(self.get_days(self.copy(first, summer)), ["2027-08-31", "2028-07-02"])

	def test_a_camp_week_that_no_season_offers_is_named(self):
		"""Labor Day Camp, three copies in a row over a leap year. The last of them falls into the season of the second."""

		def get_left_out(**values) -> list[tuple]:
			return [
				(row["title"], str(row["start_date"])) for row in get_season_to_copy(**values)["left_out"]
			]

		self.make("2027-09-03", 3, title="Labor Day 2027", session_type="Family Camp")
		self.make("2028-07-02", title="Summer 2028")
		for year in (2028, 2029):
			with at(f"{year}-08-20 12:00:00"):
				offer = get_season_to_copy()
				weeks = [frappe.get_doc("Cmp Session", row["session"]) for row in offer["sessions"]]
				copies = self.copy(*weeks)
				self.assertEqual(get_left_out(), [])
		self.assertEqual(self.get_days(copies), ["2029-08-31", "2030-06-30"])

		missing = [("Labor Day 2029", "2029-08-31")]
		with at("2029-09-10 12:00:00"):
			self.assertEqual(get_left_out(), missing)
		with at("2030-08-20 12:00:00"):
			self.assertEqual(self.get_offered(), [("Summer 2031", "2031-06-29", False)])
			self.assertEqual(get_left_out(), missing)
			self.assertEqual(get_left_out(season="2028-09-01"), missing)
			self.assertEqual(get_left_out(season="2027-09-01"), [])
			copies[0].reload()
			self.make("2030-08-30", 3, title="Labor Day 2030", copied_from=copies[0].name)
			self.assertEqual(get_left_out(), [])


class TestTitle(CopyTestCase):
	def test_only_the_years_of_its_days_go_up(self):
		for title, start, end, days, expected in (
			("Junior Camp 2026", "2026-07-05", "2026-07-10", 364, "Junior Camp 2027"),
			("New Year Camp 2026/2027", "2026-12-29", "2027-01-02", 371, "New Year Camp 2027/2028"),
			# Not the year of the new date.
			("New Year Camp 2027", "2027-01-01", "2027-01-03", 364, "New Year Camp 2028"),
			("Camp 2026", "2026-07-05", "2026-07-10", 728, "Camp 2028"),
			("Camp 2026", "2026-07-05", "2026-07-10", 380, "Camp 2027"),
			("Since 1996: Room 12026", "2026-07-05", "2026-07-10", 364, "Since 1996: Room 12026"),
			("Junior Week 1", "2026-07-05", "2026-07-10", 364, "Junior Week 1"),
		):
			with self.subTest(title):
				week = frappe._dict(title=title, start_date=getdate(start), end_date=getdate(end))
				self.assertEqual(get_new_title(week, days), expected)


class TestCopy(CopyTestCase):
	def test_each_day_in_it_moves_and_no_hour(self):
		cabin = make_cabin().name
		week = self.make(
			"2026-07-05",
			title="Junior Camp 2026",
			allow_sign_ups=0,
			capacity=60,
			description="The summer of 2026",
			# Before and after the clocks change.
			sign_ups_open_on="2026-03-01 09:00:00",
			sign_ups_close_on="2026-06-28 23:59:00",
			discounts=[{"kind": "Early Bird", "percent": 10, "valid_until": "2026-04-30"}],
			schedule=[
				{"description": "The first day", "is_header": 1},
				{
					"start": "2026-07-05 10:00:00",
					"description": "Archery",
					**self.in_cabin(cabin),
					"is_rotation": 1,
				},
				{"start": "2026-07-05 15:00:00", "end": "2026-07-05 16:30:00", "description": "Arrive"},
				{"start": "2026-07-06 21:00:00", "description": "Night Hike", **self.in_cabin(cabin)},
			],
		)
		week.db_set("publish", 1)
		with at("2026-08-10 12:00:00"):
			[copy] = self.copy(week)

		self.assertEqual(
			[
				str(copy.get(field))
				for field in ("start_date", "end_date", "sign_ups_open_on", "sign_ups_close_on")
			],
			["2027-07-04", "2027-07-09", "2027-02-28 09:00:00", "2027-06-27 23:59:00"],
		)
		self.assertEqual(str(copy.discounts[0].valid_until), "2027-04-29")
		self.assertEqual(
			[(row.idx, row.description, str(row.start), str(row.end), row.cabin) for row in copy.schedule],
			[
				(1, "The first day", "None", "None", None),
				(2, "Arrive", "2027-07-04 15:00:00", "2027-07-04 16:30:00", None),
				(3, "Night Hike", "2027-07-05 21:00:00", "None", cabin),
			],
		)
		self.assertEqual(
			(copy.title, copy.publish, copy.allow_sign_ups, copy.capacity, copy.description),
			("Junior Camp 2027", 0, 0, 60, "The summer of 2026"),
		)

	def in_cabin(self, cabin: str) -> dict:
		return {"audience": "Cabin", "cabin": cabin}

	def test_people_and_lines_of_the_old_week_bring_no_notice(self):
		week = self.make_week(
			"2026-07-05", schedule=[{"start": "2026-05-01 08:00:00", "description": "Early"}]
		)
		self.register(make_person("Anna", 10), week)
		frappe.clear_messages()
		with at("2026-08-10 12:00:00"):
			[copy] = self.copy(week)
		self.assertEqual(frappe.get_message_log(), [])
		self.assertFalse(frappe.db.exists("Cmp Registration", {"event": copy.name}))

	def test_a_camp_week_that_runs_is_copied_without_what_happens_there(self):
		"""A day camp whose hours say which medicines are due, and whose save says to fill in Leave At."""
		settings = frappe.get_doc("Cmp Settings").as_dict()
		week = self.make("2026-07-05", session_type="Day Camp Week", start_time="09:00:00", end_time=None)
		anna = frappe.get_doc("Cmp Registration", self.register(make_person("Anna", 10), week))
		stay = make_check_in(anna)
		frappe.clear_messages()
		with at("2026-07-07 12:00:00"):
			[copy] = self.copy(week)
		self.assertEqual(frappe.get_message_log(), [])
		self.assertEqual((str(copy.start_date), copy.end_time), ("2027-07-04", None))
		self.assertEqual(frappe.db.get_value("Cmp Check In", stay.name, "event"), week.name)
		self.assertFalse(frappe.db.exists("Cmp Check In", {"event": copy.name}))
		self.assertEqual(frappe.get_doc("Cmp Settings").as_dict(), settings)
		own = [
			field.fieldname
			for field in copy.meta.fields
			if field.no_copy and field.fieldname != "copied_from"
		]
		self.assertIn("publish", own)
		self.assertFalse([field for field in own if copy.get(field)])

	def test_a_second_tap_finds_the_first(self):
		weeks = [self.make("2026-06-14"), self.make("2026-07-05")]
		with at("2026-08-10 12:00:00"):
			first = self.copy(weeks[0])
			names = [copy.name for copy in self.copy(*weeks)]
			self.assertEqual(names[0], first[0].name)
			self.assertEqual([copy.name for copy in self.copy(*weeks)], names)
			self.assertEqual(frappe.db.count("Cmp Session"), 4)

	def test_a_copy_that_the_office_deleted_is_offered_again(self):
		week = self.make("2026-07-05", title="Summer 2026")
		with at("2026-08-10 12:00:00"):
			[wrong] = self.copy(week)
			with self.set_user(make_user("Camp Office")):
				client.delete("Cmp Session", wrong.name)
			self.assertEqual(self.get_offered(), [("Summer 2027", "2027-07-04", False)])
			[copy] = self.copy(week)
		self.assertEqual((copy.start_date, copy.copied_from), (wrong.start_date, week.name))

	def test_a_waiver_for_one_camp_week_is_needed_for_its_copies(self):
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		anna = make_person("Anna", 10)
		weeks = [self.make_week(add_days(nowdate(), -400)), self.make_week(add_days(nowdate(), 40))]
		waiver = make_waiver(title="Rafting", event=weeks[0].name)
		for _copy in range(2):
			weeks[-1].db_set("copied_from", weeks[-2].name)
			registration = make_registration(weeks[-1], anna)
			self.assertEqual([form.name for form in get_needed_forms(registration)], [waiver.name])
			weeks.append(self.make_week(add_days(weeks[-1].start_date, 364)))
		# One that is no copy.
		self.assertEqual(get_needed_forms(make_registration(weeks[-1], anna)), [])


class TestDialog(CopyTestCase):
	def test_it_opens_with_the_season_before_the_coming_one(self):
		self.assertEqual(self.get_offered(), [])
		summer = self.make("2026-07-05", title="Summer 2026")
		retreat = self.make("2026-10-09", 2, title="Retreat", session_type="Retreat")
		with at("2026-08-10 12:00:00"):
			self.assertEqual(self.get_offered(), [("Summer 2027", "2027-07-04", False)])
			self.copy(summer)
			self.assertEqual(self.get_offered(), [("Summer 2027", "2027-07-04", True)])
			self.assertEqual(
				self.get_offered(season=str(retreat.start_date)),
				[("Retreat", "2027-10-08", False), ("Summer 2028", "2028-07-02", False)],
			)

	def test_in_its_first_year_a_camp_copies_the_coming_season_and_never_the_copies(self):
		summer = self.make("2026-07-05", title="Summer 2026")
		with at("2026-05-10 12:00:00"):
			self.assertEqual(self.get_offered(), [("Summer 2027", "2027-07-04", False)])
			self.copy(summer)
			self.assertEqual(self.get_offered(), [("Summer 2027", "2027-07-04", True)])

	def test_a_copy_that_the_office_changed_is_shown_as_it_is_now(self):
		weeks = [
			self.make("2026-06-14"),
			self.make("2026-07-05"),
			self.make("2026-07-12", title="Seniors 2026"),
		]
		with at("2026-08-10 12:00:00"):
			copies = self.copy(*weeks[:2])
			copies[0].reload().update({"title": "Juniors", "start_date": "2027-06-14"}).save()
			offer = self.get_offered()
		self.assertEqual(offer[0], ("Juniors", "2027-06-14", True))
		self.assertEqual(offer[2], ("Seniors 2027", "2027-07-11", False))

	def test_only_who_may_create_a_camp_week_copies_one(self):
		week = self.make("2026-07-05")
		mother, child = make_person("Ruth", 40, user=make_user("Camp Family")), make_person("Anna", 10)
		make_household("Testfamily", {mother.name: "Adult", child.name: "Child"})
		users = {"a guest": "Guest", "a parent": mother.user}
		for role in (*APP_ROLES, *DESK_ROLES, "System Manager"):
			user = {"doctype": "User", "first_name": "Omar", "send_welcome_email": 0}
			user["email"] = f"{frappe.generate_hash(length=10)}@example.com"
			users[role] = frappe.get_doc({**user, "roles": [{"role": role}]}).insert().name

		with at("2026-08-10 12:00:00"):
			manager = users.pop("Camp Manager")
			for who, user in users.items():
				with self.subTest(who), self.set_user(user):
					self.assertRaises(frappe.PermissionError, get_season_to_copy)
					self.assertRaises(
						frappe.PermissionError, copy_season, "2026-07-05", [week.name], "2027-07-04"
					)
			self.assertEqual(frappe.db.count("Cmp Session"), 1)
			with self.set_user(manager):
				self.assertEqual(self.copy(week)[0].owner, manager)
