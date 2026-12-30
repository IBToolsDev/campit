# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The guard of the staff app: each job, the first and the last day of it, and all that stops it at once."""

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import (
	CHECK_TYPE,
	make_type,
)
from campit.cmp_staff.duty import (
	COUNSELOR,
	DIRECTOR,
	GATE,
	JOBS,
	NURSE,
	can_see,
	check_duty,
	get_jobs,
	get_uncleared_staff,
)
from campit.roles import take_camp_access
from campit.tests.clock import at
from campit.tests.people import make_person, make_user

NOT_COMPLETE = "Your staff checks are not complete. Please ask the camp office."
NOT_OPEN = "This is not open to you right now. Please ask the camp office."
SELECTIONS = [
	{"selection": "Camper"},
	{"selection": "Counselor", "is_staff": 1},
	{"selection": "Lifeguard", "is_staff": 1},
]
# The role profile of each job. A counselor needs none but the one of every family.
PROFILES = {
	COUNSELOR: "Camp Family",
	GATE: "Camp Gate Volunteer",
	NURSE: "Camp Nurse",
	DIRECTOR: "Camp Office",
}


def set_name(user: str, first_name: str, last_name: str) -> None:
	names = {"first_name": first_name, "last_name": last_name, "full_name": f"{first_name} {last_name}"}
	frappe.db.set_value("User", user, names)
	frappe.local.fullnames = {}


class DutyTestCase(RegistrationTestCase):
	"""A camp week that began two days ago and ends in four, and one user with a person for each job: `users[job]` and
	`people[job]`. All staff need one check, and the four have it.
	"""

	def setUp(self):
		super().setUp()
		# Only what the test makes counts, whatever the site has.
		frappe.db.delete("Cmp Pickup Restriction")
		frappe.db.delete("Cmp Check In")
		days = {"start_date": self.day(-400), "end_date": self.day(-395)}
		frappe.db.set_value("Cmp Session", {"end_date": (">=", nowdate())}, days, update_modified=False)
		for doctype in (CHECK_TYPE, "Cmp Question Set"):
			frappe.db.set_value(doctype, {"is_active": 1}, "is_active", 0)
		self.set_switch("enable_health_center", 1)
		self.check_type = make_type().name
		self.week = self.make_running_week()
		self.people, self.users, self.checks = {}, {}, {}
		for job, name in zip(JOBS, ("Micah", "Joel", "Phoebe", "Boaz"), strict=True):
			person = make_person(name, 30)
			self.people[job] = person
			self.users[job] = self.give_login(person, PROFILES[job])
			self.checks[job] = make_check(person.name, self.check_type, days=-30)
		self.place = make_registration(self.week, self.people[COUNSELOR], selection="Counselor")

	def set_switch(self, switch: str, value: int) -> None:
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", switch, value)
		frappe.clear_document_cache("Cmp Settings")

	def day(self, days: int) -> str:
		return add_days(nowdate(), days)

	def make_running_week(
		self, title: str = "Junior Week", first: int = -2, last: int = 4, **values
	) -> Document:
		"""A camp week from the day *first* to the day *last*, counted from today."""
		values = {"session_type": "Resident Week", "selections": SELECTIONS, **values}
		return make_open_session(title=title, start_date=self.day(first), end_date=self.day(last), **values)

	def give_login(self, person: Document, profile: str) -> str:
		"""Link *person* to a new user with the role profile *profile*, who has the same name."""
		user = make_user(profile)
		set_name(user, person.first_name, person.last_name)
		person.reload().update({"user": user}).save()
		return user

	def make_camper(self, first_name: str = "Anna", week: Document | None = None, **values) -> Document:
		"""The confirmed registration of a new camper of nine years, who signed up late."""
		values.setdefault("override_reason", "The director said yes")
		return make_registration(week or self.week, make_person(first_name, 9), **values)

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def get_weeks(self, user: str, job: str) -> list[str]:
		return [week.name for week in self.call(user, check_duty, job)]

	def assert_refused(self, user: str, words: str, method, *args, **kwargs) -> None:
		with self.assertRaises(frappe.PermissionError) as refusal:
			self.call(user, method, *args, **kwargs)
		self.assertEqual(str(refusal.exception), words)
		frappe.clear_messages()

	def assert_only(self, jobs: str | tuple[str, ...], method, *args, **kwargs) -> None:
		"""Nobody but those with one of *jobs* gets an answer from *method*: no other job, no parent, no guest, and none
		of those with the job after their check has ended. A nurse and a Camp Manager need no check, so theirs is refused.
		"""
		jobs = (jobs,) if isinstance(jobs, str) else jobs
		others = {
			**{job: user for job, user in self.users.items() if job not in jobs},
			"parent": make_user("Camp Family"),
			"guest": "Guest",
		}
		for who, user in others.items():
			with self.subTest(who):
				self.assert_refused(user, NOT_OPEN, method, *args, **kwargs)
		for job in jobs:
			with self.subTest(job, check="ended"):
				frappe.db.savepoint("campit_check")
				ended = (
					{"status": "Not Cleared"} if job in (NURSE, DIRECTOR) else {"expires_on": self.day(-1)}
				)
				self.checks[job].db_set(ended)
				self.assert_refused(self.users[job], NOT_COMPLETE, method, *args, **kwargs)
				frappe.db.rollback(save_point="campit_check")


class TestJobs(DutyTestCase):
	def test_each_user_has_their_own_jobs(self):
		jobs = {job: self.call(user, get_jobs) for job, user in self.users.items()}
		# A Camp Manager can stand at the gate too.
		self.assertEqual(
			jobs, {COUNSELOR: [COUNSELOR], GATE: [GATE], NURSE: [NURSE], DIRECTOR: [GATE, DIRECTOR]}
		)
		for job, own in jobs.items():
			for other in JOBS:
				with self.subTest(user=job, job=other):
					if other in own:
						self.assertIn(self.week.name, self.get_weeks(self.users[job], other))
					else:
						self.assert_refused(self.users[job], NOT_OPEN, check_duty, other)
		for user in ("Guest", make_user("Camp Family"), make_user("Camp Treasurer")):
			self.assertEqual(self.call(user, get_jobs), [])
			self.assert_refused(user, NOT_OPEN, check_duty, COUNSELOR)

	def test_a_counselor_gets_their_own_place_with_the_camp_week(self):
		[week] = self.call(self.users[COUNSELOR], check_duty, COUNSELOR)
		self.assertEqual(
			(week.name, week.title, week.session_type, week.registration, week.selection, week.cabin),
			(self.week.name, "Junior Week", "Resident Week", self.place.name, "Counselor", None),
		)
		self.assertTrue(week.has_nights)
		self.week.db_set("session_type", "Day Camp Week")
		[week] = self.call(self.users[COUNSELOR], check_duty, COUNSELOR)
		self.assertFalse(week.has_nights)

	def test_from_the_day_before_the_first_day_until_the_last(self):
		"""Each edge at one minute before and after midnight."""
		first, last = self.week.start_date, self.week.end_date
		moments = {
			f"{add_days(first, -2)} 23:59": False,
			f"{add_days(first, -1)} 00:01": True,
			f"{last} 23:59": True,
			f"{add_days(last, 1)} 00:01": False,
		}
		for moment, is_open in moments.items():
			with at(moment):
				for job, user in self.users.items():
					with self.subTest(moment=moment, job=job):
						if is_open:
							self.assertIn(self.week.name, self.get_weeks(user, job))
						else:
							self.assertNotIn(self.week.name, self.find_weeks(user, job))

	def find_weeks(self, user: str, job: str) -> list[str]:
		"""Other camp weeks of the site can run on that day."""
		try:
			return self.get_weeks(user, job)
		except frappe.PermissionError:
			frappe.clear_messages()
			return []

	def test_somebody_who_is_still_here_keeps_the_gate_open_and_not_the_cabin(self):
		check_in = make_check_in(self.make_camper())
		with at(f"{self.day(6)} 09:00"):
			for job in (GATE, NURSE, DIRECTOR):
				self.assertIn(self.week.name, self.get_weeks(self.users[job], job), job)
			self.assert_refused(self.users[COUNSELOR], NOT_OPEN, check_duty, COUNSELOR)
			check_in.save_by_code(status=RELEASED)
			for job in (GATE, NURSE, DIRECTOR):
				self.assertNotIn(self.week.name, self.find_weeks(self.users[job], job), job)

	def test_two_camp_weeks_at_once_show_both(self):
		other = self.make_running_week("Day Camp", -1, 1, session_type="Day Camp Week")
		later = self.make_running_week("Canoe Trip", 5, 9)
		for week in (other, later):
			make_registration(week, self.people[COUNSELOR], selection="Counselor", override_reason="Two jobs")
		weeks = self.get_weeks(self.users[COUNSELOR], COUNSELOR)
		self.assertEqual(weeks, [self.week.name, other.name])
		gate = self.get_weeks(self.users[GATE], GATE)
		self.assertLessEqual({self.week.name, other.name}, set(gate))
		self.assertNotIn(later.name, gate)

	def test_the_nurse_has_no_job_while_the_health_center_is_off(self):
		self.set_switch("enable_health_center", 0)
		self.assertEqual(self.call(self.users[NURSE], get_jobs), [])
		self.assert_refused(self.users[NURSE], NOT_OPEN, check_duty, NURSE)


class TestWhatStopsTheNextRequest(DutyTestCase):
	"""Each user has just worked, and something changes before their next request."""

	def test_a_place_that_is_cancelled(self):
		self.assertEqual(self.get_weeks(self.users[COUNSELOR], COUNSELOR), [self.week.name])
		self.call(self.users[DIRECTOR], self.place.cancel, "Moved away")
		self.assert_refused(self.users[COUNSELOR], NOT_OPEN, check_duty, COUNSELOR)

	def test_a_role_that_is_taken_away(self):
		self.assertEqual(self.call(self.users[GATE], get_jobs), [GATE])
		take_camp_access(self.users[GATE], "Camp Gate Volunteer")
		# Another request that ran a moment ago can leave the old roles in Frappe's cache.
		frappe.cache.hset("roles", self.users[GATE], ["Camp Gate", "All", "Guest"])
		self.addCleanup(frappe.clear_cache, user=self.users[GATE])
		self.assert_refused(self.users[GATE], NOT_OPEN, check_duty, GATE)

	def test_a_check_that_ends(self):
		"""A counselor needs it until the last day of the camp week, and the gate needs it today."""
		for job, last_day, is_open in (
			(COUNSELOR, 4, True),
			(COUNSELOR, 3, False),
			(GATE, 0, True),
			(GATE, -1, False),
		):
			with self.subTest(job, last_day=last_day):
				self.checks[job].db_set("expires_on", self.day(last_day))
				if is_open:
					self.assertIn(self.week.name, self.get_weeks(self.users[job], job))
				else:
					self.assert_refused(self.users[job], NOT_COMPLETE, check_duty, job)

	def test_a_missing_check_stops_a_volunteer_and_neither_the_nurse_nor_a_camp_manager(self):
		for job, check in self.checks.items():
			check.db_set("expires_on", self.day(-1))
			with self.subTest(job):
				if job in (NURSE, DIRECTOR):
					self.assertIn(self.week.name, self.get_weeks(self.users[job], job))
				else:
					self.assert_refused(self.users[job], NOT_COMPLETE, check_duty, job)
		self.assertIn(self.week.name, self.get_weeks(self.users[DIRECTOR], GATE))

	def test_a_refused_background_check_stops_everyone_in_every_job(self):
		make_registration(self.week, self.people[DIRECTOR], selection="Counselor")
		self.assertEqual(self.call(self.users[DIRECTOR], get_jobs), [COUNSELOR, GATE, DIRECTOR])
		for job, check in self.checks.items():
			check.db_set("status", "Not Cleared")
			with self.subTest(job):
				self.assertEqual(self.call(self.users[job], get_jobs), [])
				self.assert_refused(self.users[job], NOT_COMPLETE, check_duty, job)
		for job in (COUNSELOR, GATE):
			self.assert_refused(self.users[DIRECTOR], NOT_COMPLETE, check_duty, job)

	def test_a_training_with_a_no_is_a_missing_check(self):
		"""Only a background check keeps a Camp Manager from their work."""
		training = make_type(kind="Training").name
		for job in (GATE, DIRECTOR):
			make_check(self.people[job].name, training, "Not Cleared", -10)
		self.assertIn(self.week.name, self.get_weeks(self.users[DIRECTOR], DIRECTOR))
		self.assert_refused(self.users[GATE], NOT_COMPLETE, check_duty, GATE)

	def test_the_gate_needs_a_person_and_an_office_does_not(self):
		self.assert_refused(make_user("Camp Gate Volunteer"), NOT_COMPLETE, check_duty, GATE)
		frappe.db.set_value(CHECK_TYPE, self.check_type, "is_active", 0)
		self.assert_refused(make_user("Camp Gate Volunteer"), NOT_COMPLETE, check_duty, GATE)
		for profile, job in (("Camp Office", DIRECTOR), ("Camp Office", GATE), ("Camp Nurse", NURSE)):
			self.assertIn(self.week.name, self.get_weeks(make_user(profile), job))


class TestWhoIsHidden(DutyTestCase):
	def setUp(self):
		super().setUp()
		self.ben = self.make_camper("Ben").attendee

	def test_a_restriction_hides_the_child_from_the_counselor_and_the_gate(self):
		for job in (COUNSELOR, GATE):
			with self.subTest(job):
				self.assertTrue(self.call(self.users[job], can_see, self.ben))
				restrict(self.ben, self.people[job].name)
				self.assertFalse(self.call(self.users[job], can_see, self.ben))
				self.assertTrue(self.call(self.users[job], can_see, self.make_camper().attendee))

	def test_the_office_pages_show_every_child_so_the_app_does_too(self):
		for profile in ("Camp Office", "Camp Nurse", "Camp Director"):
			person = make_person("Omar", 45)
			user = self.give_login(person, profile)
			restrict(self.ben, person.name)
			with self.subTest(profile):
				self.assertTrue(self.call(user, can_see, self.ben))

	def test_a_user_without_a_person_is_known_by_their_name(self):
		user = make_user("Camp Gate Volunteer")
		restrict(self.ben, None, restricted_name="Omar Testfamily")
		self.assertTrue(self.call(user, can_see, self.ben))
		set_name(user, "omar", "testfamily")
		self.assertFalse(self.call(user, can_see, self.ben))

	def test_a_restriction_that_is_over_hides_nobody(self):
		restrict(self.ben, self.people[GATE].name, valid_until=self.day(0))
		self.assertFalse(self.call(self.users[GATE], can_see, self.ben))
		with at(f"{self.day(1)} 00:01"):
			self.assertTrue(self.call(self.users[GATE], can_see, self.ben))


class TestUnclearedStaff(DutyTestCase):
	def setUp(self):
		# The nurses of the other tests.
		frappe.db.delete("Has Role", {"role": "Camp Health", "parenttype": "User"})
		super().setUp()

	def get(self) -> list[tuple]:
		return [(row.person_name, row.position, row.event) for row in get_uncleared_staff([self.week.name])]

	def test_the_staff_of_the_camp_week_and_the_nurses(self):
		self.assertEqual(self.get(), [])
		for check in self.checks.values():
			check.db_set("expires_on", self.day(-1))
		expected = [("Micah Testfamily", "Counselor", self.week.name), ("Phoebe Testfamily", "Nurse", None)]
		self.assertEqual(self.get(), expected)
		# With a place in the camp week she is one of its staff, once.
		make_registration(self.week, self.people[NURSE], selection="Lifeguard")
		self.assertEqual(self.get()[1], ("Phoebe Testfamily", "Lifeguard", self.week.name))
		self.assertEqual(get_uncleared_staff([]), [])

	def test_a_camp_without_staff_checks_has_nobody_to_ask(self):
		frappe.db.set_value(CHECK_TYPE, self.check_type, "is_active", 0)
		make_user("Camp Nurse")
		self.assertEqual(get_uncleared_staff([self.week.name]), [])
