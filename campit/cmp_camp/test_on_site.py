# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is at camp, who is still to come and who was never released, around midnight and at the end of a camp week."""

import frappe
from frappe.model.document import Document
from frappe.utils import get_datetime

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.on_site import (
	get_expected,
	get_not_released,
	get_on_site,
	get_stays,
	is_on_site,
	refuse_while_on_site,
)
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR
from campit.cmp_staff.test_duty import DutyTestCase
from campit.tests.clock import at

AT_CAMP = "This camper is at camp. Release them first."


class OnSiteTestCase(DutyTestCase):
	"""Junior Week with nights and Day Camp without, both running, with Anna and Ben."""

	def setUp(self):
		super().setUp()
		self.day_camp = self.make_running_week(
			"Day Camp", session_type="Day Camp Week", start_time="09:00:00", end_time="16:00:00"
		)
		self.anna = self.make_camper("Anna")
		self.ben = self.make_camper("Ben", self.day_camp)

	def arrive(self, registration: Document, moment: str, **values) -> Document:
		return make_check_in(registration, arrived_on=get_datetime(moment), **values)

	def get_here(self, moment: str, find=get_on_site, *args) -> dict[str, bool]:
		"""{registration: is_overdue} of *find* at *moment*."""
		with at(moment):
			return {row.registration: row.is_overdue for row in find(*args)}


class TestOnSite(OnSiteTestCase):
	def test_a_row_says_who_is_where(self):
		self.anna.db_set("cabin", make_cabin().name)
		check_in = make_check_in(self.anna)
		moved = make_cabin().name
		self.anna.db_set("cabin", moved)
		[row] = get_on_site()
		self.assertEqual(
			row,
			{
				"check_in": check_in.name,
				"registration": self.anna.name,
				"person": self.anna.attendee,
				"event": self.week.name,
				"cabin": moved,
				"is_staff": 0,
				"arrived_on": check_in.arrived_on,
				"is_overdue": False,
			},
		)
		self.assertEqual(get_on_site([self.day_camp.name]), [])
		self.assertEqual(get_on_site([]), [])
		self.assertEqual(is_on_site(self.anna.name), check_in.name)

	def test_a_day_camper_counts_until_midnight(self):
		today, tomorrow = self.day(0), self.day(1)
		self.arrive(self.ben, f"{today} 08:55")
		for moment, here, left_open in (
			(f"{today} 15:59", {self.ben.name: False}, {}),
			(f"{today} 16:01", {self.ben.name: True}, {}),
			(f"{today} 23:59", {self.ben.name: True}, {}),
			(f"{tomorrow} 00:01", {}, {self.ben.name: True}),
		):
			with self.subTest(moment):
				self.assertEqual(self.get_here(moment), here)
				self.assertEqual(self.get_here(moment, get_not_released), left_open)

	def test_a_camper_of_a_week_with_nights_counts_until_somebody_releases_them(self):
		"""Without an End Time the camp week ends at midday of its last day."""
		check_in = self.arrive(self.anna, f"{self.day(0)} 14:00")
		for moment, is_overdue in (
			(f"{self.day(0)} 23:59", False),
			(f"{self.day(1)} 00:01", False),
			(f"{self.day(4)} 11:59", False),
			(f"{self.day(4)} 12:01", True),
			(f"{self.day(6)} 09:00", True),
		):
			with self.subTest(moment):
				self.assertEqual(self.get_here(moment), {self.anna.name: is_overdue})
				self.assertEqual(self.get_here(moment, get_not_released), {})
		check_in.save_by_code(status=RELEASED, collected_at=get_datetime(f"{self.day(6)} 10:00"))
		self.assertEqual(self.get_here(f"{self.day(6)} 10:01"), {})

	def test_a_camp_week_of_one_day_has_no_night(self):
		retreat = self.make_running_week("Quiet Day", 0, 0, session_type="Retreat")
		guest = self.make_camper("Omar", retreat)
		self.arrive(guest, f"{self.day(0)} 08:00")
		self.assertEqual(self.get_here(f"{self.day(0)} 23:00"), {guest.name: False})
		self.assertEqual(self.get_here(f"{self.day(1)} 00:01"), {})
		self.assertEqual(self.get_here(f"{self.day(1)} 00:01", get_not_released), {guest.name: True})


class TestExpected(OnSiteTestCase):
	def get_expected(self, moment: str, *args) -> set[str]:
		with at(moment):
			rows = get_expected([self.week.name, self.day_camp.name], *args)
			return {row.registration for row in rows if row.registration != self.place.name}

	def test_a_week_with_nights_expects_everyone_on_its_first_day_alone(self):
		first = self.week.start_date
		for moment, is_expected in (
			(f"{self.day(-3)} 12:00", False),
			(f"{first} 00:01", True),
			(f"{first} 23:59", True),
			(f"{self.day(-1)} 00:01", False),
		):
			with self.subTest(moment):
				self.assertEqual(self.anna.name in self.get_expected(moment), is_expected)
		check_in = self.arrive(self.anna, f"{first} 14:00")
		self.assertNotIn(self.anna.name, self.get_expected(f"{first} 15:00"))
		# A child who goes to the dentist on that day has come.
		check_in.save_by_code(status=RELEASED, collected_at=get_datetime(f"{first} 15:00"))
		self.assertNotIn(self.anna.name, self.get_expected(f"{first} 16:00"))
		check_in.save_by_code(status=UNDONE)
		self.assertIn(self.anna.name, self.get_expected(f"{first} 16:00"))

	def test_a_day_camp_expects_everyone_on_each_day(self):
		self.arrive(self.ben, f"{self.day(0)} 09:00")
		for moment, is_expected in (
			(f"{self.day(-3)} 12:00", False),
			(f"{self.day(0)} 09:30", False),
			(f"{self.day(1)} 00:01", True),
			(f"{self.day(4)} 23:59", True),
			(f"{self.day(5)} 00:01", False),
		):
			with self.subTest(moment):
				self.assertEqual(self.ben.name in self.get_expected(moment), is_expected)

	def test_nobody_is_counted_twice_and_the_gate_still_sees_both(self):
		"""Someone who stays from one camp week into the next, and a cook with two places."""
		ending = self.make_camper("Mia", self.make_running_week("Senior Week", -5, 0))
		make_check_in(ending)
		weeks = [self.make_running_week("Canoe Trip", 0, 6), self.make_running_week("Family Camp", 0, 2)]
		mia = frappe._dict(name=ending.attendee)
		stays = make_registration(weeks[0], mia, override_reason="She stays").name
		cook = [make_registration(week, self.people[COUNSELOR], selection="Counselor").name for week in weeks]
		sessions = [week.name for week in weeks]
		[row] = get_expected(sessions)
		self.assertIn(row.registration, cook)
		rows = get_expected(sessions, each_registration=True)
		self.assertEqual({row.registration for row in rows}, {stays, *cook})

	def test_only_a_confirmed_place_is_expected(self):
		for status in ("Pending", "Waitlisted", "Cancelled"):
			self.ben.db_set("status", status)
			self.assertNotIn(self.ben.name, self.get_expected(f"{self.day(0)} 08:00"), status)


class TestStays(OnSiteTestCase):
	def test_each_stay_and_when_it_ended(self):
		today = self.day(0)
		first = self.arrive(self.anna, f"{self.day(-2)} 14:00")
		first.save_by_code(status=RELEASED, collected_at=get_datetime(f"{today} 09:00"))
		self.arrive(self.anna, f"{today} 08:00", status=UNDONE)
		self.arrive(self.anna, f"{today} 14:00")
		self.arrive(self.ben, f"{self.day(-1)} 09:00")

		def get(since: str) -> list[tuple]:
			stays = get_stays([self.anna.name, self.ben.name], since)
			return [(stay.registration, str(stay.start), stay.until and str(stay.until)) for stay in stays]

		back = (self.anna.name, f"{today} 14:00:00", None)
		away = (self.anna.name, f"{self.day(-2)} 14:00:00", f"{today} 09:00:00")
		# Nobody released Ben, and a day camper sleeps at home.
		forgotten = (self.ben.name, f"{self.day(-1)} 09:00:00", f"{today} 00:00:00")
		self.assertEqual(get(f"{self.day(-3)} 00:00"), [away, forgotten, back])
		self.assertEqual(get(f"{today} 00:00"), [away, back])
		self.assertEqual(get(f"{today} 09:00"), [back])


class TestRegistrationOfSomeoneHere(OnSiteTestCase):
	def test_it_is_neither_cancelled_nor_moved(self):
		check_in = make_check_in(self.anna)
		with self.set_user(self.users[DIRECTOR]):
			for change in (
				lambda: self.anna.cancel("Homesick"),
				lambda: self.anna.move(self.day_camp.name, override_reason="Homesick"),
			):
				self.assertRaisesRegex(frappe.ValidationError, AT_CAMP, change)
			self.assertEqual(self.anna.reload().status, "Confirmed")

			check_in.save_by_code(status=RELEASED)
			self.anna.move(self.day_camp.name, override_reason="Homesick")
			self.anna.cancel("Homesick")
		self.assertEqual(self.anna.reload().status, "Cancelled")

	def test_a_day_camper_whom_nobody_released_is_released_first(self):
		self.arrive(self.ben, f"{self.day(-1)} 09:00")
		self.assertRaisesRegex(frappe.ValidationError, AT_CAMP, refuse_while_on_site, self.ben.name)
