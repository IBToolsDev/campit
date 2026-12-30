# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which season comes and which was last, what a season is called, who was at camp, and who is back."""

import frappe
from frappe.utils import add_days, getdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import make_session
from campit.cmp_camp.seasons import (
	CAMP,
	FAMILY_CAMP,
	KINDS,
	RETREAT,
	get_back,
	get_campers,
	get_closing_season,
	get_coming_season,
	get_day_inside,
	get_kind,
	get_last_season,
	get_name,
	get_next_season,
	get_seasons,
)
from campit.cmp_camp.seats import DECLINED
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user
from campit.tests.shipped import get_doctypes

SELECTIONS = [{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}]


class SeasonTestCase(RegistrationTestCase):
	"""A camp without a camp week, whose season starts in September."""

	def setUp(self):
		super().setUp()
		# Each camp week of the site counts, so there are only those of the test.
		self.clear()
		self.start_in("September")

	def clear(self) -> None:
		for doctype in ("Cmp Registration", "Cmp Session"):
			frappe.db.delete(doctype)
			# A camp week of the test can have the number of one that is gone.
			frappe.db.delete("Version", {"ref_doctype": doctype})

	def start_in(self, month: str) -> None:
		self.enterContext(self.change_settings("Cmp Settings", season_start_month=month))

	def make_weeks(self, *weeks: str | tuple[str, str]) -> None:
		"""Camp weeks that no family sees. Each is its first day, or (its first day, its session type)."""
		for week in weeks:
			day, session_type = (week, "Resident Week") if isinstance(week, str) else week
			make_session(start_date=day, end_date=add_days(day, 5), session_type=session_type).insert()

	def make_week(self, day: str, session_type: str = "Resident Week", days: int = 5, **values):
		"""A camp week from *day* that takes campers and staff."""
		dates = {"start_date": day, "end_date": add_days(day, days)}
		return make_open_session(session_type=session_type, selections=SELECTIONS, **dates, **values)

	def register(self, person, week, status: str = "Confirmed", selection: str = "Camper") -> str:
		"""A place in *week*, given on the day before it began. Returns the name of the registration."""
		# With a reason the office also takes someone for a camp week that is not published.
		place = {"selection": selection, "override_reason": "The director said yes"}
		with at(add_days(week.start_date, -1)):
			registration = make_registration(week, person, **place)
		registration.db_set("status", status)
		return registration.name


class TestSeasons(SeasonTestCase):
	def assert_coming(self, cases: tuple) -> None:
		"""Each case is (the camp weeks, today, the coming season)."""
		for weeks, today, season in cases:
			with self.subTest(weeks=weeks, today=today):
				self.clear()
				self.make_weeks(*weeks)
				with at(f"{today} 12:00:00"):
					self.assertEqual(get_coming_season(), getdate(season))

	def test_the_coming_season_is_the_one_of_the_next_camp_week(self):
		self.assert_coming(
			(
				((), "2027-08-10", "2026-09-01"),
				(("2027-07-04",), "2027-03-10", "2026-09-01"),
				(("2027-06-20", "2027-07-18"), "2027-07-01", "2026-09-01"),
				# From the first day of the last camp week on, before anybody made one for the next summer.
				(("2027-06-20", "2027-07-18"), "2027-07-17", "2026-09-01"),
				(("2027-06-20", "2027-07-18"), "2027-07-18", "2027-09-01"),
				(("2027-06-20", "2027-07-18"), "2027-07-24", "2027-09-01"),
				(("2027-07-18", "2028-07-16", "2029-07-15"), "2027-07-24", "2027-09-01"),
				# A retreat in March and a week in July.
				(("2027-03-05", "2027-07-18"), "2027-03-11", "2026-09-01"),
				# A summer without camp.
				(("2026-07-05",), "2027-10-14", "2027-09-01"),
				(("2026-07-05",), "2028-01-14", "2027-09-01"),
				(("2026-07-05", "2028-07-02"), "2026-08-14", "2027-09-01"),
			)
		)

	def test_a_retreat_does_not_end_the_season_of_the_summer_camp(self):
		summer, retreat = "2027-07-18", ("2027-10-08", "Retreat")
		family_camp = ("2027-09-03", "Family Camp")
		self.assert_coming(
			(
				# Before anybody made a camp week for the next summer, and after.
				((summer, retreat), "2027-10-14", "2027-09-01"),
				((summer, retreat, "2028-07-16"), "2027-10-14", "2027-09-01"),
				((summer, family_camp), "2027-09-09", "2027-09-01"),
				((summer, ("2027-08-06", "Family Camp")), "2027-08-12", "2027-09-01"),
				# The summer camp ends it.
				((summer, retreat, "2028-07-16"), "2028-07-22", "2028-09-01"),
				# Where there is no camp of this kind, the last one of any kind ends it.
				((("2027-03-05", "Weekend"), retreat), "2027-10-14", "2028-09-01"),
				((family_camp, retreat), "2027-10-14", "2028-09-01"),
			)
		)

	def test_a_retreat_after_the_summer_camp_does_not_hold_the_next_one_back(self):
		"""In a season from January, the retreat in October belongs to the summer before it."""
		self.start_in("January")
		weeks = ("2027-07-04", ("2027-10-22", "Retreat"))
		self.assert_coming(
			(
				((*weeks, "2028-07-02"), "2027-07-03", "2027-01-01"),
				((*weeks, "2028-07-02"), "2027-09-20", "2028-01-01"),
				((*weeks, "2028-07-02"), "2027-10-23", "2028-01-01"),
				((*weeks, ("2028-03-10", "Retreat"), "2028-07-02"), "2027-09-20", "2028-01-01"),
				# While a camp week of this summer is still to come, or none of the next one is made.
				((*weeks, "2027-10-29", "2028-07-02"), "2027-09-20", "2027-01-01"),
				(weeks, "2027-09-20", "2027-01-01"),
				# A season without a summer camp.
				((weeks[1], "2028-07-02"), "2027-09-20", "2027-01-01"),
			)
		)

	def test_a_camp_week_counts_without_campers_and_unpublished(self):
		week = self.make_week("2027-07-18")
		self.register(make_person("Anna", 10), week, "Cancelled")
		for publish in (1, 0):
			week.db_set("publish", publish)
			for today, season in (("2027-07-17", "2026-09-01"), ("2027-07-24", "2027-09-01")):
				with self.subTest(publish=publish, today=today), at(f"{today} 12:00:00"):
					self.assertEqual(get_coming_season(), getdate(season))

	def test_a_camp_week_belongs_to_the_season_of_its_first_day(self):
		self.assert_coming(
			(
				# On the last day of a season, and into the next one.
				(("2027-08-31",), "2027-08-30", "2026-09-01"),
				(("2027-08-31",), "2027-08-31", "2027-09-01"),
				(("2027-08-31",), "2027-09-03", "2027-09-01"),
				(("2027-09-01",), "2027-08-31", "2027-09-01"),
			)
		)

	def test_a_season_that_starts_in_january(self):
		self.start_in("January")
		self.assert_coming(
			(
				(("2027-07-04",), "2027-07-03", "2027-01-01"),
				(("2027-07-04",), "2027-07-10", "2028-01-01"),
				# Over New Year.
				(("2026-12-28",), "2026-12-27", "2026-01-01"),
				(("2026-12-28",), "2026-12-30", "2027-01-01"),
				(("2026-12-28",), "2027-01-01", "2027-01-01"),
			)
		)

	def test_a_season_that_ends_on_29_february(self):
		self.start_in("March")
		self.assert_coming(
			(
				(("2028-02-29",), "2028-02-28", "2027-03-01"),
				(("2028-02-29",), "2028-02-29", "2028-03-01"),
				(("2028-03-01",), "2028-02-29", "2028-03-01"),
			)
		)

	def test_the_last_season_is_one_with_campers(self):
		anna, ben = make_person("Anna", 10), make_person("Ben", 10)
		with at("2027-08-10 12:00:00"):
			self.assertIsNone(get_last_season())
			self.register(anna, self.make_week("2024-07-07"))
			first = self.make_week("2025-07-06")
			self.register(anna, first)
			# A summer to which nobody came.
			empty = self.make_week("2026-07-05")
			self.register(anna, empty, "Cancelled")
			self.register(ben, empty, "Waitlisted")
			self.register(make_person("Micah", 30), empty, selection="Counselor")
			self.assertEqual(get_last_season(), getdate("2024-09-01"))

			# The office takes an old camp week off the site.
			first.db_set("publish", 0)
			self.assertEqual(get_last_season(), getdate("2024-09-01"))

			# This summer counts once it is over, and not while a camp week is still to come.
			self.register(ben, self.make_week("2027-07-04"))
			later = self.make_week("2027-08-15")
			self.assertEqual(get_last_season(), getdate("2024-09-01"))
			later.delete(ignore_permissions=True)
			self.assertEqual(get_last_season(), getdate("2026-09-01"))

		# As a message sees it that was written before (Cmp Message.season_start).
		self.assertEqual(get_last_season(getdate("2026-09-01")), getdate("2024-09-01"))

		# And it stays the last one after a retreat in October.
		self.register(anna, self.make_week("2027-10-08", "Retreat"))
		with at("2027-10-14 12:00:00"):
			self.assertEqual(get_last_season(), getdate("2026-09-01"))

	def test_the_next_season_is_one_with_a_camp_week(self):
		self.make_weeks("2025-07-06", "2025-08-31", ("2027-10-08", "Retreat"), "2029-07-01")
		season = getdate("2024-09-01")
		self.assertEqual(get_next_season(season, RETREAT), getdate("2027-09-01"))
		self.assertEqual(get_next_season(season, CAMP), getdate("2028-09-01"))
		self.assertIsNone(get_next_season(season, FAMILY_CAMP))
		self.assertIsNone(get_next_season(getdate("2028-09-01"), CAMP))

	def test_the_name_has_the_years_in_which_the_camp_weeks_begin(self):
		season = getdate("2026-09-01")
		self.assertIsNone(get_name(season))
		# Over New Year.
		self.make_weeks("2026-12-28")
		self.assertEqual(get_name(season), "2026")
		self.make_weeks("2027-07-04", "2027-08-31", "2027-09-01")
		self.assertEqual(get_name(season), "2026/2027")

	def test_a_season_is_remembered_by_a_day_that_stays_in_it(self):
		season = getdate("2026-09-01")
		for week, day in (
			(None, "2027-03-01"),
			(("2026-09-18", "Retreat"), "2026-09-18"),
			(("2027-08-27", "Retreat"), "2027-08-27"),
			("2027-06-20", "2027-06-20"),
			("2027-07-04", "2027-07-04"),
		):
			with self.subTest(week):
				if week:
					self.make_weeks(week)
				self.assertEqual(get_day_inside(season), getdate(day))

	def test_no_season_is_not_the_one_of_today(self):
		anna = make_person("Anna", 10)
		self.register(anna, self.make_week(getdate()))
		self.assertEqual((get_name(None), get_next_season(None, CAMP), get_campers(None)), (None, None, []))
		self.assertEqual(get_back([anna.name], None), {anna.name: set()})


class TestFilter(SeasonTestCase):
	def test_each_season_with_a_camp_week_is_there_once(self):
		self.make_weeks("2024-07-07", "2025-10-10", "2026-07-05", "2026-07-12", "2027-07-04")
		with self.set_user(make_user("Camp Office")):
			self.assertEqual(
				[(row["season"], row["name"]) for row in get_seasons()],
				[
					(getdate("2026-09-01"), "2027"),
					(getdate("2025-09-01"), "2025/2026"),
					(getdate("2023-09-01"), "2024"),
				],
			)

	def test_which_seasons_have_a_camp_week_behind_them_or_before_them(self):
		self.make_weeks("2026-07-05", "2026-07-12", "2027-07-04")
		for today, seasons, closing in (
			("2026-07-04", [(False, True), (False, True)], None),
			("2026-07-10", [(False, True), (False, True)], None),
			("2026-07-11", [(False, True), (True, True)], "2025-09-01"),
			# The last camp week began.
			("2026-07-12", [(False, True), (True, False)], "2025-09-01"),
			("2027-07-09", [(False, False), (True, False)], "2025-09-01"),
			("2027-07-10", [(True, False), (True, False)], "2026-09-01"),
		):
			with self.subTest(today), at(f"{today} 12:00:00"):
				found = [(row["has_past_week"], row["has_week_to_come"]) for row in get_seasons()]
				self.assertEqual(found, seasons)
				self.assertEqual(get_closing_season(), closing and getdate(closing))

	def test_two_seasons_of_one_year_have_different_names(self):
		self.make_weeks("2025-07-06", "2026-06-14", "2026-07-05", "2026-10-09")
		names = [row["name"] for row in get_seasons()]
		self.assertEqual(names, ["2026 (October)", "2026 (June)", "2025"])

	def test_only_a_camp_manager_asks(self):
		self.make_weeks("2027-07-04")
		mother, child = make_person("Ruth", 40, user=make_user("Camp Family")), make_person("Anna", 10)
		make_household("Testfamily", {mother.name: "Adult", child.name: "Child"})
		users = {"a guest": "Guest", "a parent": mother.user}
		for role in (*APP_ROLES, *DESK_ROLES, "System Manager"):
			user = {"doctype": "User", "first_name": "Omar", "send_welcome_email": 0}
			user["email"] = f"{frappe.generate_hash(length=10)}@example.com"
			users[role] = frappe.get_doc({**user, "roles": [{"role": role}]}).insert().name

		with self.set_user(users.pop("Camp Manager")):
			self.assertEqual([row["name"] for row in get_seasons()], ["2027"])
		for who, user in users.items():
			with self.subTest(who), self.set_user(user):
				self.assertRaises(frappe.PermissionError, get_seasons)


class TestCampers(SeasonTestCase):
	"""The season of the summer of 2027, for Anna and Ben."""

	def setUp(self):
		super().setUp()
		self.season = getdate("2026-09-01")
		self.anna, self.ben = make_person("Anna", 10), make_person("Ben", 10)

	def test_the_campers_are_those_with_a_confirmed_place(self):
		household = make_household("Testfamily", {self.anna.name: "Child", self.ben.name: "Child"})
		last_day = self.make_week("2027-08-31", "Retreat", publish=0)
		junior = self.make_week("2027-07-04")
		names = [
			self.register(self.anna, junior),
			self.register(self.ben, junior),
			self.register(self.anna, last_day),
		]
		self.register(make_person("Micah", 30), junior, selection="Counselor")
		for status in ("Pending", "Waitlisted", "Cancelled"):
			self.register(make_person("Clara", 10), junior, status)
		for day in ("2026-08-31", "2027-09-01"):
			self.register(make_person("Levi", 10), self.make_week(day))

		campers = get_campers(self.season)
		self.assertEqual([row.registration for row in campers], names)
		self.assertEqual({row.is_staff for row in campers}, {0})
		self.assertEqual(
			[(row.attendee, row.household, row.event, row.session_type) for row in campers],
			[
				(self.anna.name, household.name, junior.name, "Resident Week"),
				(self.ben.name, household.name, junior.name, "Resident Week"),
				(self.anna.name, household.name, last_day.name, "Retreat"),
			],
		)

	def test_a_camper_is_back_for_the_kinds_that_they_come_to(self):
		self.register(self.anna, self.make_week("2026-10-09", "Retreat"))
		self.assertEqual(self.get_back(), {self.anna.name: {RETREAT}, self.ben.name: set()})

		self.register(self.anna, self.make_week("2027-06-14", "Day Camp Week"))
		self.register(self.ben, self.make_week("2027-08-31", "Family Camp", publish=0))
		self.assertEqual(self.get_back(), {self.anna.name: {CAMP, RETREAT}, self.ben.name: {FAMILY_CAMP}})
		for days in ("2025-09-01", "2027-09-01"):
			self.assertEqual(self.get_back(getdate(days)), {self.anna.name: set(), self.ben.name: set()})

	def test_each_registration_counts_that_is_not_cancelled(self):
		week = self.make_week("2027-07-04")
		name = self.register(self.anna, week)
		for status, is_back, has_come_back in (
			("Pending", True, False),
			("Waitlisted", True, False),
			("Confirmed", True, True),
			("Cancelled", False, False),
		):
			with self.subTest(status):
				frappe.db.set_value("Cmp Registration", name, "status", status)
				self.assertEqual(self.get_back()[self.anna.name], {CAMP} if is_back else set())
				came = self.get_back(confirmed_only=True)[self.anna.name]
				self.assertEqual(came, {CAMP} if has_come_back else set())

	def test_who_was_declined_by_the_camp_is_not_invited_again(self):
		name = self.register(self.anna, self.make_week("2027-07-04"))
		values = {"status": "Cancelled", "cancel_reason": DECLINED}
		frappe.db.set_value("Cmp Registration", name, values)
		self.assertEqual(self.get_back()[self.anna.name], {CAMP})
		self.assertEqual(self.get_back(confirmed_only=True)[self.anna.name], set())
		# Not on the staff, and perhaps as a camper.
		frappe.db.set_value("Cmp Registration", name, "is_staff", 1)
		self.assertEqual(self.get_back()[self.anna.name], set())

	def test_a_place_on_the_staff_counts_for_every_kind(self):
		name = self.register(self.anna, self.make_week("2027-07-04"), selection="Counselor")
		self.assertEqual(self.get_back()[self.anna.name], {CAMP, RETREAT, FAMILY_CAMP})

		frappe.db.set_value("Cmp Registration", name, "status", "Cancelled")
		self.assertEqual(self.get_back()[self.anna.name], set())

	def test_many_people_take_one_query(self):
		self.register(self.anna, self.make_week("2027-07-04"))
		self.get_back()
		people = [self.anna.name, *(f"CPER-TEST-{number}" for number in range(499))]
		with self.assertQueryCount(1):
			back = get_back(people, self.season)
		self.assertEqual((len(back), back[self.anna.name]), (500, {CAMP}))
		with self.assertQueryCount(0):
			self.assertEqual(get_back([], self.season), {})

	def get_back(self, season=None, **values) -> dict[str, set[str]]:
		return get_back((person.name for person in (self.anna, self.ben)), season or self.season, **values)

	def test_each_session_type_has_a_kind(self):
		fields = {field["fieldname"]: field for field in get_doctypes()["Cmp Session"]["fields"]}
		types = [option for option in fields["session_type"]["options"].split("\n") if option]
		self.assertEqual(sorted(types), sorted(KINDS), "Write a new session type into seasons.KINDS")
		self.assertEqual([get_kind(name) for name in types], [KINDS[name] for name in types])
		# One that the camp added itself.
		self.assertEqual(get_kind("Canoe Trip"), CAMP)
