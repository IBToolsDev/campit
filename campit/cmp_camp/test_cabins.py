# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets a bed in which cabin, what the board shows, and what a cabin does on a day.

Two people who take the last bed at once are in tests/test_bed_races.py.
"""

import json
from unittest.mock import patch

import frappe
from frappe.client import set_value
from frappe.core.doctype.data_import.importer import UPDATE
from frappe.desk.doctype.bulk_update.bulk_update import submit_cancel_or_update_docs
from frappe.utils import add_days, nowdate

from campit.cmp_camp.cabins import fill_rotation, find_names, get_board, get_schedule, place
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.cmp_staff.test_duty import DutyTestCase
from campit.roles import APP_ROLES, DESK_ROLES
from campit.staff_app import get_own_campers
from campit.tests.people import make_household, make_person, make_user

SELECTIONS = [{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}]
APART = "These two can't share a cabin. See the pickup restrictions."


class CabinTestCase(RegistrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete("Cmp Pickup Restriction")
		self.office = make_user("Camp Office")
		self.week = self.make_week()

	def make_week(self, first: int = 30, last: int = 35, **values):
		"""A camp week from the day *first* to the day *last*, counted from today."""
		days = {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), last)}
		return make_open_session(selections=SELECTIONS, **{"session_type": "Resident Week", **days, **values})

	def make_camper(self, first_name: str = "Anna", age: int = 9, week=None, **values):
		"""The registration of someone new, who has the *values* that belong to a person."""
		of_person = {key: values.pop(key) for key in ("gender", "last_name", "nickname") if key in values}
		person = make_person(first_name, age, **{"gender": "Female", **of_person})
		return make_registration(week or self.week, person, **values)

	def make_counselor(self, first_name: str = "Micah", **values):
		return self.make_camper(first_name, 30, selection="Counselor", **values)

	def place(self, cabin: str | None, *registrations, **shown) -> dict[str, str]:
		"""{registration: why} of those that did not go into *cabin*, which the office moves from where they are."""
		seen = {row.name: frappe.db.get_value(row.doctype, row.name, "cabin") for row in registrations}
		with self.set_user(self.office):
			result = place(self.week.name, json.dumps({**seen, **shown}), cabin)
		self.assertCountEqual(
			result["placed"] + [row["registration"] for row in result["refused"]], {**seen, **shown}
		)
		return {row["registration"]: row["why"] for row in result["refused"]}

	def get_cabin(self, registration) -> str | None:
		return frappe.db.get_value(registration.doctype, registration.name, "cabin")

	def get_board(self) -> tuple[dict, dict]:
		"""The people and the cabins of the board, each by name."""
		with self.set_user(self.office):
			board = get_board(self.week.name)
		return (
			{row.registration: row for row in board["people"]},
			{row.name: row for row in board["cabins"]},
		)


class TestBeds(CabinTestCase):
	def test_a_cabin_has_beds_for_campers_and_counselors_take_none(self):
		cabin = make_cabin(capacity=2).name
		counselor, anna, clara, dora = (
			self.make_counselor(),
			self.make_camper("Anna"),
			self.make_camper("Clara"),
			self.make_camper("Dora"),
		)
		self.assertEqual(self.place(cabin, counselor, anna, clara, dora), {dora.name: f"{cabin} is full."})
		self.assertEqual([self.get_cabin(row) for row in (counselor, clara, dora)], [cabin, cabin, None])
		self.assertEqual(self.place(cabin, self.make_counselor("Omar")), {})
		self.assertEqual(self.get_board()[1][cabin].taken, 2)

		# Whoever is in there already stays, and a free bed goes to the next one.
		self.assertEqual(self.place(cabin, anna), {})
		self.assertEqual(self.place(None, anna), {})
		self.assertEqual(self.place(cabin, dora), {})

	def test_without_a_number_there_is_no_limit(self):
		cabin = make_cabin(capacity=0).name
		self.assertEqual(self.place(cabin, *(self.make_camper() for _number in range(3))), {})

	def test_staff_housing_counts_the_staff_and_someone_in_two_camp_weeks_once(self):
		cabin = make_cabin(capacity=1, is_staff_housing=1).name
		cook, other = self.make_counselor("Cora"), self.make_counselor("Omar")
		self.assertEqual(self.place(cabin, cook), {})
		week, self.week = self.week, self.make_week(33, 36)
		again = make_registration(
			self.week, frappe.get_doc("Cmp Person", cook.attendee), selection="Counselor"
		)
		self.assertEqual(self.place(cabin, again), {})
		self.week = week
		self.assertEqual(self.place(cabin, other), {other.name: f"{cabin} is full."})

	def test_beds_count_over_every_camp_week_on_the_same_days(self):
		"""The one day that two camp weeks share is enough. One that begins when the other ends shares none."""
		cabin = make_cabin(capacity=1).name
		pending = self.make_camper()
		pending.db_set("status", "Pending")
		self.assertEqual(self.place(cabin, pending), {})
		for first, last, is_free in ((35, 40, True), (34, 40, False), (25, 30, True), (25, 31, False)):
			week = self.make_week(first, last)
			camper = self.make_camper(week=week)
			with self.subTest(first=first, last=last):
				self.week, before = week, self.week
				self.assertEqual(
					self.place(cabin, camper), {} if is_free else {camper.name: f"{cabin} is full."}
				)
				self.assertEqual(self.get_board()[1][cabin].elsewhere, 0 if is_free else 1)
				self.place(None, camper)
				self.week = before

	def test_a_household_of_four_of_whom_two_fit(self):
		cabin = make_cabin(capacity=3).name
		self.place(cabin, self.make_camper())
		children = [self.make_camper(name, last_name="Miller") for name in ("Ada", "Beth", "Cleo", "Dina")]
		refused = self.place(cabin, *children)
		self.assertEqual(refused, dict.fromkeys((row.name for row in children[2:]), f"{cabin} is full."))
		self.assertEqual([self.get_cabin(row) for row in children], [cabin, cabin, None, None])


class TestWhatIsRefused(CabinTestCase):
	def test_who_does_not_fit_in_which_cabin(self):
		girls, boys = make_cabin(gender="Female").name, make_cabin(gender="Male").name
		housing, closed = make_cabin(is_staff_housing=1).name, make_cabin(is_active=0).name
		girl, boy = self.make_camper(), self.make_camper("Ben", gender="Male")
		unknown, counselor = self.make_camper("Kim", gender="Unverified"), self.make_counselor(gender="Male")
		for cabin, registration, why in (
			(girls, boy, f"{girls} is for girls and women."),
			(boys, girl, f"{boys} is for boys and men."),
			(girls, counselor, f"{girls} is for girls and women."),
			(housing, girl, f"Only staff sleep in {housing}."),
			(closed, girl, f"{closed} is switched off."),
			(girls, unknown, None),
			(boys, counselor, None),
			(housing, counselor, None),
			(make_cabin().name, boy, None),
		):
			with self.subTest(cabin=cabin, registration=registration.title):
				self.assertEqual(self.place(cabin, registration), {registration.name: why} if why else {})

	def test_an_adult_and_a_child_from_whom_a_restriction_keeps_them(self):
		cabin, other = make_cabin().name, make_cabin().name
		ben, dan = self.make_camper("Ben"), self.make_counselor("Dan")
		restrict(ben.attendee, dan.attendee)
		self.assertEqual(self.place(cabin, ben, dan), {dan.name: APART})
		self.assertEqual(self.place(other, dan), {})
		self.assertEqual(self.place(other, ben, self.make_camper("Carl")), {ben.name: APART})

		# With another camp week on the same days he is there too.
		week, self.week = self.week, self.make_week(33, 40)
		again = make_registration(
			self.week, frappe.get_doc("Cmp Person", dan.attendee), selection="Counselor"
		)
		self.assertEqual(self.place(cabin, again), {again.name: APART})
		self.week = week

	def test_a_restriction_that_comes_later_shows_on_the_board(self):
		cabin = make_cabin().name
		ben, dan, anna = self.make_camper("Ben"), self.make_counselor("Dan"), self.make_camper()
		self.assertEqual(self.place(cabin, ben, dan, anna), {})
		restrict(ben.attendee, dan.attendee)
		people = self.get_board()[0]
		self.assertEqual(
			{name: people[name].warning for name in people},
			{ben.name: APART, dan.name: APART, anna.name: None},
		)

	def test_only_a_camp_manager_reads_the_board_and_moves_someone(self):
		cabin, camper = make_cabin().name, self.make_camper()
		users = {role: self.make_worker(role) for role in {*APP_ROLES, *DESK_ROLES} - {"Camp Manager"}}
		for who, user in {
			**users,
			"guest": "Guest",
			"System Manager": self.make_worker("System Manager"),
		}.items():
			with self.subTest(who), self.set_user(user):
				self.assertRaises(frappe.PermissionError, get_board, self.week.name)
				self.assertRaises(frappe.PermissionError, place, self.week.name, {camper.name: None}, cabin)
		self.assertIsNone(self.get_cabin(camper))

	def make_worker(self, role: str) -> str:
		"""No role profile gives one role alone."""
		user = make_user("Camp Family")
		frappe.get_doc("User", user).update({"role_profiles": [], "roles": [{"role": role}]}).save()
		return user

	def test_whom_somebody_else_has_moved_meanwhile_stays(self):
		eagle, bear, wolf = (make_cabin().name for _number in range(3))
		anna, clara = self.make_camper(), self.make_camper("Clara")
		self.place(eagle, anna, clara)
		self.place(bear, anna)
		# The board of the other one still shows both in the first cabin.
		refused = self.place(wolf, **{anna.name: eagle, clara.name: eagle})
		self.assertEqual(refused, {anna.name: "Someone else has just moved them."})
		self.assertEqual([self.get_cabin(row) for row in (anna, clara)], [bear, wolf])

	def test_who_has_no_place_in_the_camp_week_gets_no_cabin(self):
		cabin = make_cabin().name
		cancelled, waiting, other = (
			self.make_camper(),
			self.make_camper(),
			self.make_camper(week=self.make_week(50, 55)),
		)
		cancelled.cancel("Moved away")
		waiting.db_set("status", "Waitlisted")
		no_place = "They have no place in this camp week any more."
		for name in (cancelled.name, waiting.name, other.name, "CREG-999999"):
			with self.subTest(name):
				self.assertEqual(self.place(cabin, **{name: None}), {name: no_place})


class TestTheField(CabinTestCase):
	def test_nothing_but_place_changes_the_cabin(self):
		eagle, bear = make_cabin().name, make_cabin().name
		camper = self.make_camper()
		self.place(eagle, camper)

		def save_form():
			camper.reload().update({"cabin": bear, "bed_label": "Top bunk"}).save()

		# It would store this test for good.
		@patch.object(frappe.db, "commit")
		def edit_in_the_list(_commit):
			submit_cancel_or_update_docs("Cmp Registration", [camper.name], "update", {"cabin": bear})

		ways = {
			"form": save_form,
			"client": lambda: set_value("Cmp Registration", camper.name, "cabin", bear),
			"list": edit_in_the_list,
		}
		for way, change in ways.items():
			with self.subTest(way), self.set_user(self.office):
				change()
				self.assertEqual(self.get_cabin(camper), eagle)
		# The bed is for the form, and belongs to the cabin.
		self.assertEqual(camper.reload().bed_label, "Top bunk")
		self.place(bear, camper)
		self.assertEqual((camper.reload().cabin, camper.bed_label), (bear, None))

	def test_nobody_imports_registrations(self):
		"""With an import that a camp allows, each row is saved as the form saves it."""
		data_import = {
			"doctype": "Data Import",
			"reference_doctype": "Cmp Registration",
			"import_type": UPDATE,
		}
		self.assertRaises(frappe.ValidationError, frappe.get_doc(data_import).insert)

	def test_what_empties_a_cabin(self):
		"""Cancelled, back on the waitlist and moved. A camper who is taken back needs a cabin again."""
		cabin = make_cabin().name

		def cancel(registration):
			registration.cancel("Moved away")

		def wait(registration):
			registration.save_by_code(status="Waitlisted")

		def move(registration):
			registration.move(self.make_week(60, 65).name)

		for change in (cancel, wait, move):
			camper = self.make_camper()
			self.place(cabin, camper)
			camper.reload().update({"bed_label": "Top bunk"}).save()
			change(camper)
			with self.subTest(change.__name__):
				self.assertEqual((camper.reload().cabin, camper.bed_label), (None, None))
			if change is cancel:
				camper.reinstate()
				self.assertEqual((camper.reload().status, camper.cabin), ("Confirmed", None))

	def test_a_cabin_stays_on_while_its_camp_week_is_running(self):
		"""Before and after the camp week, the office switches it off, and campers stay in it."""
		for first, last, is_running in ((-2, 2, True), (1, 5, True), (3, 8, False), (-9, -3, False)):
			cabin, week = make_cabin(), self.make_week()
			registration = self.make_camper(week=week)
			registration.save_by_code(cabin=cabin.name)
			days = {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), last)}
			frappe.db.set_value("Cmp Session", week.name, days)
			cabin.is_active = 0
			with self.subTest(first=first, last=last):
				if is_running:
					self.assertRaisesRegex(frappe.ValidationError, "sleep in", cabin.save)
				else:
					cabin.save()
				self.assertRaises(frappe.LinkExistsError, cabin.delete)

			registration.cancel("Moved away")
			cabin.reload().update({"is_active": 0}).save()
			cabin.delete()


class TestTheBoard(CabinTestCase):
	def test_what_it_shows_of_each_person(self):
		cabin = make_cabin(min_age=8, max_age=10, min_grade="Grade 3", max_grade="Grade 5").name
		mother, ada = make_person("Ruth", 40), make_person("Ada", 7, gender="Female")
		home = make_household("Miller", {mother.name: "Adult", ada.name: "Child"})
		group = make_group(self.week)
		ada = make_registration(self.week, ada, household=home.name, group_reservation=group.name)
		counselor = self.make_counselor()
		self.place(cabin, ada, counselor)
		self.make_camper(week=self.make_week(60, 65))

		people, cabins = self.get_board()
		self.assertEqual(people.keys(), {ada.name, counselor.name})
		row = people[ada.name]
		self.assertEqual(
			(row.name, row.household_name, row.age, row.cabin), ("Ada Testfamily", "Miller", 7, cabin)
		)
		church = frappe.db.get_value("Cmp Organization", group.organization, "organization_name")
		self.assertEqual((row.church, row.is_staff, row.is_outside, row.is_cleared), (church, 0, True, True))
		self.assertTrue(people[counselor.name].is_staff)
		self.assertFalse(people[counselor.name].is_outside)
		self.assertEqual((cabins[cabin].taken, cabins[cabin].elsewhere, cabins[cabin].min_age), (1, 0, 8))

	def test_the_beds_of_another_camp_week_are_a_part_of_those_that_are_taken(self):
		"""A counselor sleeps in the cabin of the campers and takes none of its beds."""
		cabin = make_cabin(capacity=3).name
		week, self.week = self.week, self.make_week(33, 36)
		self.place(cabin, self.make_camper("Zoe"), self.make_counselor("Cora"))
		self.week = week
		self.place(cabin, self.make_camper("Ada"), self.make_counselor("Omar"))
		found = self.get_board()[1][cabin]
		self.assertEqual((found.taken, found.elsewhere), (2, 1))

	def test_a_grade_outside_those_of_the_cabin(self):
		cabin = make_cabin(min_grade="Grade 3").name
		year = int(self.week.start_date[:4])
		campers = {}
		for grade, graduation_year in ((1, year + 12), (5, year + 8)):
			campers[grade] = self.make_camper()
			values = {"graduation_year": graduation_year}
			frappe.get_doc("Cmp Person", campers[grade].attendee).update(values).save()
		self.place(cabin, *campers.values())
		people = self.get_board()[0]
		self.assertEqual([people[row.name].is_outside for row in campers.values()], [True, False])

	def test_a_cabin_that_is_switched_off_shows_while_somebody_is_in_it(self):
		used, unused = make_cabin(), make_cabin(is_active=0)
		camper = self.make_camper()
		self.place(used.name, camper)
		used.reload().update({"is_active": 0}).save()
		cabins = self.get_board()[1]
		self.assertIn(used.name, cabins)
		self.assertNotIn(unused.name, cabins)

	def test_a_counselor_who_is_not_cleared_shows_so(self):
		frappe.db.delete("Cmp Background Check Type")
		counselor = self.make_counselor()
		self.assertTrue(self.get_board()[0][counselor.name].is_cleared)
		frappe.get_doc(
			{"doctype": "Cmp Background Check Type", "type": frappe.generate_hash(), "kind": "Training"}
		).insert()
		self.assertFalse(self.get_board()[0][counselor.name].is_cleared)


class TestRequests(CabinTestCase):
	def ask(self, text: str, *others) -> tuple[list, bool | None]:
		"""Whom the board finds in *text*, the request of someone new who sleeps in the first cabin."""
		asking = self.make_camper("Zoe", roommate_request=text)
		self.place(self.cabin, asking)
		row = self.get_board()[0][asking.name]
		return row.friends, row.is_met

	def setUp(self):
		super().setUp()
		self.cabin = make_cabin().name
		self.other_cabin = make_cabin().name

	def test_a_full_name_without_regard_to_case_accents_and_spaces(self):
		jose = self.make_camper("José", last_name="Núñez", gender="Male")
		mary = self.make_camper("Mary Ann", last_name="O'Brien")
		self.place(self.cabin, jose)
		self.assertEqual(self.ask("With jose  nunez, please"), ([jose.name], True))
		self.assertEqual(self.ask("maryann o'brien/JOSÉ NÚÑEZ"), ([mary.name, jose.name], False))
		self.place(self.cabin, mary)
		self.assertEqual(self.ask("Mary Ann OBrien and Jose Nunez"), ([mary.name, jose.name], True))
		self.place(self.other_cabin, jose)
		self.assertEqual(self.ask("Jose Nunez"), ([jose.name], False))

	def test_what_names_nobody_for_certain_stays_as_it_is(self):
		self.make_camper("Anna", last_name="Smith")
		self.make_camper("Anna", last_name="Smith")
		self.make_camper("Ben", last_name=None)
		self.make_counselor("Micah", last_name="Turner")
		for text in (
			"Anna Smith",
			"Joanna Smithson",
			"Anna",
			"Ben",
			"Micah Turner",
			"the girls of her church",
			"",
		):
			with self.subTest(text):
				self.assertEqual(self.ask(text), ([], None))

	def test_a_longer_name_means_no_shorter_one(self):
		self.assertEqual(find_names("Anna Smith Jones", {"annasmith", "annasmithjones"}), ["annasmithjones"])
		self.assertEqual(find_names("Joanna Smith", {"annasmith"}), [])


class TestTheScheduleOfACabin(DutyTestCase):
	def setUp(self):
		super().setUp()
		self.cabin = make_cabin(gender="Female").name
		self.other = make_cabin(gender="Male").name
		day = nowdate()
		lines = (
			("08:00", "Breakfast", "Everyone", None),
			("07:00", "Staff meeting", "Staff", None),
			("09:00", "Tea with Ruth", "Girls", None),
			("09:00", "Football", "Boys", None),
			("10:00", "Canoeing", "Cabin", self.cabin),
			("10:00", "Archery", "Cabin", self.other),
		)
		schedule = [
			{"start": f"{day} {time}:00", "description": text, "audience": audience, "cabin": cabin}
			for time, text, audience, cabin in lines
		]
		schedule.append(
			{"start": f"{self.day(1)} 00:00:00", "description": "Night hike", "audience": "Everyone"}
		)
		self.week.reload().update({"schedule": schedule}).save()

	def read(self, day: str | None = None) -> list[str]:
		rows = self.call(self.users[COUNSELOR], get_schedule, self.week.name, day or nowdate())
		return [row.description for row in rows]

	def test_a_counselor_reads_the_lines_that_are_for_their_cabin(self):
		general = ["Staff meeting", "Breakfast"]
		for cabin, expected in (
			(self.cabin, [*general, "Tea with Ruth", "Canoeing"]),
			(self.other, [*general, "Football", "Archery"]),
			(make_cabin().name, [*general, "Tea with Ruth", "Football"]),
			(None, [*general, "Tea with Ruth", "Football"]),
		):
			self.place.db_set("cabin", cabin)
			with self.subTest(cabin=cabin):
				self.assertEqual(self.read(), expected)
		self.assertEqual(self.read(self.day(1)), ["Night hike"])
		self.assertEqual(self.read(self.day(2)), [])

	def test_only_a_counselor_of_the_camp_week_reads_it(self):
		self.assert_only(COUNSELOR, get_schedule, self.week.name, nowdate())
		other = self.make_running_week("Day Camp")
		self.assertRaises(
			frappe.PermissionError, self.call, self.users[COUNSELOR], get_schedule, other.name, nowdate()
		)
		for job in (GATE, NURSE, DIRECTOR):
			self.assertRaises(
				frappe.PermissionError, self.call, self.users[job], get_schedule, self.week.name, nowdate()
			)

	def test_a_counselor_in_a_cabin_has_its_campers(self):
		anna, ben = self.make_camper("Anna"), self.make_camper("Ben")
		self.call(
			self.users[DIRECTOR], place, self.week.name, {self.place.name: None, anna.name: None}, self.cabin
		)
		self.call(self.users[DIRECTOR], place, self.week.name, {ben.name: None}, make_cabin().name)
		[week] = self.call(self.users[COUNSELOR], self.get_own_weeks)
		self.assertEqual(self.call(self.users[COUNSELOR], get_own_campers, week), [anna.name])

	def get_own_weeks(self):
		from campit.cmp_staff.duty import check_duty

		return check_duty(COUNSELOR)


class TestRotation(CabinTestCase):
	def setUp(self):
		super().setUp()
		self.cabins = [
			make_cabin(room_name=f"{name} {frappe.generate_hash(length=6)}").name for name in "ABCD"
		]
		self.activities = ["Swimming", "Canoeing", "Archery", "Crafts"]
		self.blocks = [{"start": "14:00:00", "end": "15:00:00"}, {"start": "10:00", "end": "11:00"}]
		self.days = [self.week.start_date, add_days(self.week.start_date, 1)]

	def fill(self, **values) -> list[dict]:
		given = {
			"days": self.days,
			"blocks": self.blocks,
			"cabins": self.cabins,
			"activities": self.activities,
			"preview": False,
			**values,
		}
		with self.set_user(self.office):
			return fill_rotation(self.week.name, **given)

	def get_stored(self) -> list[tuple]:
		rows = frappe.get_doc("Cmp Session", self.week.name).schedule
		return [(str(row.start), str(row.end), row.description, row.audience, row.cabin) for row in rows]

	def test_each_cabin_does_each_activity_once_and_no_two_do_one_at_once(self):
		"""Four blocks in two days, for four cabins and four activities."""
		lines = self.fill(preview=True)
		self.assertEqual(self.get_stored(), [])
		self.assertEqual(self.fill(), lines)
		stored = self.get_stored()
		self.assertEqual(len(stored), 16)
		first = f"{self.days[0]} 10:00:00"
		self.assertEqual(stored[0], (first, f"{self.days[0]} 11:00:00", "Swimming", "Cabin", self.cabins[0]))
		for cabin in self.cabins:
			done = [activity for _start, _end, activity, _audience, where in stored if where == cabin]
			self.assertCountEqual(done, self.activities)
		for start in {start for start, *_rest in stored}:
			self.assertCountEqual([row[2] for row in stored if row[0] == start], self.activities)

	def test_a_second_run_replaces_only_what_the_first_one_wrote(self):
		typed = {"start": f"{self.days[0]} 10:00:00", "description": "Photo", "audience": "Cabin"}
		self.week.reload().append("schedule", {**typed, "cabin": self.cabins[0]})
		self.week.save()
		self.fill()
		self.fill(
			days=self.days[1:], blocks=self.blocks[:1], cabins=self.cabins[:2], activities=["Hike", "Rest"]
		)
		stored = self.get_stored()
		self.assertEqual(stored[0][2], "Photo")
		# On the second day the other two cabins keep the rotation of the first run.
		second = [row for row in stored if row[0].startswith(str(self.days[1]))]
		self.assertCountEqual(
			[(row[4], row[2]) for row in second if row[4] in self.cabins[:2]],
			[(self.cabins[0], "Hike"), (self.cabins[1], "Rest")],
		)
		self.assertEqual(len(second), 2 + 4)
		self.assertEqual(len(stored), 1 + 8 + 6)

	def test_what_it_refuses(self):
		late = add_days(self.week.end_date, 1)
		for values, words in (
			({"activities": ["Swimming", "Archery"]}, "two cabins would be at one activity"),
			({"activities": []}, "Choose the days"),
			({"days": [late]}, "days of this camp week"),
			({"blocks": [{"start": "11:00", "end": "10:00"}]}, "an end after its start"),
			({"blocks": [{"start": "10:00", "end": "12:00"}, {"start": "11:00", "end": "13:00"}]}, "overlap"),
		):
			with self.subTest(words), self.assertRaises(frappe.ValidationError) as refusal:
				self.fill(**values)
			self.assertIn(words, str(refusal.exception))
		self.assertEqual(self.get_stored(), [])
		self.assertEqual(len(self.fill(activities=["Swimming", "Archery"], allow_sharing=True)), 16)

		for user in (make_user("Camp Nurse"), make_user("Camp Counselor"), "Guest"):
			with self.set_user(user):
				self.assertRaises(
					frappe.PermissionError, fill_rotation, self.week.name, self.days, self.blocks, [], []
				)
