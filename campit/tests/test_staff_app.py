# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The shell of the staff app: the jobs of a user, their own campers, and who gets the photo of a camper."""

import frappe

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import CHECK_TYPE
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, JOBS, NURSE, check_duty
from campit.cmp_staff.test_duty import NOT_COMPLETE, DutyTestCase
from campit.photos import get_photo
from campit.staff_app import get_camper_photo, get_own_campers, get_staff_app, get_way_in
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_photos import get_picture

NOT_FOUND = "We can't find this camper."


class StaffAppTestCase(DutyTestCase):
	"""Anna is in the cabin of the counselor, and Ben in another one."""

	def setUp(self):
		super().setUp()
		self.cabin, self.other_cabin = make_cabin().name, make_cabin().name
		self.place.db_set("cabin", self.cabin)
		self.anna, self.ben = self.make_camper("Anna"), self.make_camper("Ben")
		self.anna.db_set("cabin", self.cabin)
		self.ben.db_set("cabin", self.other_cabin)

	def add_photo(self, person: str) -> bytes:
		content = get_picture((60, 60))
		file = {
			"doctype": "File",
			"file_name": f"{frappe.generate_hash(length=8)}.jpg",
			"content": content,
			"is_private": 1,
			"attached_to_doctype": "Cmp Person",
			"attached_to_name": person,
		}
		frappe.db.set_value("Cmp Person", person, "photo", frappe.get_doc(file).insert().file_url)
		return content


class TestShell(StaffAppTestCase):
	def test_each_user_gets_their_jobs_with_the_camp_weeks(self):
		self.assertEqual(
			{job: self.call(user, get_staff_app)["jobs"] for job, user in self.users.items()},
			{COUNSELOR: [COUNSELOR], GATE: [GATE], NURSE: [NURSE], DIRECTOR: [GATE, DIRECTOR]},
		)
		app = self.call(self.users[COUNSELOR], get_staff_app)
		self.assertIsNone(app["message"])
		[week] = app["sessions"][COUNSELOR]
		self.assertEqual((week.name, week.cabin), (self.week.name, self.cabin))

	def test_a_user_without_a_job_gets_nothing(self):
		for user in ("Guest", make_user("Camp Family"), make_user("Camp Treasurer")):
			app = self.call(user, get_staff_app)
			self.assertEqual((app["jobs"], app["sessions"], app["message"]), ([], {}, None))

	def test_everyone_reads_that_their_checks_are_not_complete_and_never_more(self):
		expected = {COUNSELOR: [], GATE: [], NURSE: [NURSE], DIRECTOR: [GATE, DIRECTOR]}
		for job, check in self.checks.items():
			check.db_set("expires_on", self.day(-1))
			with self.subTest(job):
				app = self.call(self.users[job], get_staff_app)
				self.assertEqual((app["jobs"], app["message"]), (expected[job], NOT_COMPLETE))
				self.assertNotIn(self.check_type, frappe.as_json(app))
				self.assertNotIn(check.name, frappe.as_json(app))

	def test_a_camp_without_staff_checks_says_nothing_about_them(self):
		frappe.db.set_value(CHECK_TYPE, self.check_type, "is_active", 0)
		for profile in ("Camp Office", "Camp Nurse"):
			self.assertIsNone(self.call(make_user(profile), get_staff_app)["message"])

	def test_the_word_of_the_camp_for_a_cabin(self):
		self.assertEqual(self.call(self.users[COUNSELOR], get_staff_app)["cabin_label"], "Cabin")
		self.set_switch("cabin_label", "Tent")
		self.assertEqual(self.call(self.users[COUNSELOR], get_staff_app)["cabin_label"], "Tent")

	def get_gate_tab(self, moment: str) -> str:
		with at(moment):
			return self.call(self.users[GATE], get_staff_app)["gate_opens_on"]

	def test_the_gate_opens_where_the_next_family_comes(self):
		"""Of a camp week with nights, until Sunday, and then of the one that begins on that Sunday too."""
		frappe.db.set_value("Cmp Session", {"name": ("!=", self.week.name)}, "end_date", self.day(-400))
		first, last = self.day(-2), self.day(4)
		for moment, tab in (
			(f"{first} 09:00", "arrive"),
			(f"{first} 16:00", "arrive"),
			(f"{self.day(1)} 16:00", "arrive"),
			(f"{last} 09:00", "depart"),
			(f"{last} 16:00", "depart"),
		):
			self.assertEqual(self.get_gate_tab(moment), tab, moment)
		self.make_running_week("Senior Week", 4, 9)
		self.assertEqual(self.get_gate_tab(f"{last} 11:59"), "depart")
		self.assertEqual(self.get_gate_tab(f"{last} 12:00"), "arrive")

	def test_a_day_camp_comes_before_midday_and_goes_after_it(self):
		self.week.db_set("session_type", "Day Camp Week")
		frappe.db.set_value("Cmp Session", {"name": ("!=", self.week.name)}, "end_date", self.day(-400))
		for day in (-2, 0, 4):
			self.assertEqual(self.get_gate_tab(f"{self.day(day)} 11:59"), "arrive")
			self.assertEqual(self.get_gate_tab(f"{self.day(day)} 12:00"), "depart")
		self.assertEqual(self.get_gate_tab(f"{self.day(-3)} 12:00"), "arrive", "The day before the first")


class TestWayIn(StaffAppTestCase):
	def get(self, user: str) -> tuple[bool, bool, bool]:
		way = self.call(user, get_way_in)
		return way["has_family"], way["has_staff_app"], way["starts_in_staff_app"]

	def test_someone_without_a_family_starts_at_their_work(self):
		for job, user in self.users.items():
			self.assertEqual(self.get(user), (False, True, True), job)
		person = self.people[COUNSELOR].name
		make_household("Testfamily", {person: "Adult"})
		self.assertEqual(self.get(self.users[COUNSELOR]), (True, True, False))

	def test_a_family_finds_no_way_to_the_staff_app(self):
		user = make_user("Camp Family")
		self.assertEqual(self.get(user), (False, False, False))

	def test_between_two_camp_weeks_a_nurse_still_starts_there_and_an_applicant_does_not(self):
		"""Someone with the role of a family has forms to fill in before the camp week."""
		with at(f"{self.day(5)} 09:00"):
			frappe.db.set_value("Cmp Session", {"name": ("!=", self.week.name)}, "end_date", self.day(-400))
			self.assertEqual(self.get(self.users[COUNSELOR]), (False, False, False))
			self.assertEqual(self.get(self.users[NURSE]), (False, False, True))

	def test_a_nurse_with_something_to_finish_finds_the_way_when_no_camp_week_runs(self):
		copy = {"registration": self.anna.name, "event": self.week.name, "status": "Accepted"}
		medicine = make_medication(self.anna.attendee, first_dose_on=f"{self.day(0)} 18:00", **copy)
		self.assertEqual(
			self.call(self.users[NURSE], get_staff_app)["still_open"], 0, "The camp week goes on"
		)
		with at(f"{self.day(5)} 09:00"):
			frappe.db.set_value("Cmp Session", {"name": ("!=", self.week.name)}, "end_date", self.day(-400))
			self.assertEqual(self.get(self.users[NURSE]), (False, True, True))
			app = self.call(self.users[NURSE], get_staff_app)
			self.assertEqual((app["jobs"], app["still_open"]), ([], 1))
			for job in (COUNSELOR, GATE, DIRECTOR):
				self.assertEqual(self.call(self.users[job], get_staff_app)["still_open"], 0, job)
			medicine.db_set("status", "Returned")
			self.assertEqual(self.get(self.users[NURSE]), (False, False, True))

	def test_whoever_reads_that_a_check_is_missing_finds_the_way_too(self):
		self.checks[COUNSELOR].db_set("expires_on", self.day(-1))
		make_household("Testfamily", {self.people[COUNSELOR].name: "Adult"})
		self.assertEqual(self.get(self.users[COUNSELOR]), (True, True, False))


class TestOwnCampers(StaffAppTestCase):
	def get(self) -> list[str]:
		with self.set_user(self.users[COUNSELOR]):
			[week] = check_duty(COUNSELOR)
			return get_own_campers(week)

	def test_the_confirmed_campers_of_the_own_cabin(self):
		self.assertEqual(self.get(), [self.anna.name])
		# Another counselor in the cabin is no camper, and last week is over.
		omar = make_registration(self.week, make_person("Omar", 40), selection="Counselor")
		before = self.make_camper("Mia", self.make_running_week("Senior Week", -9, -3))
		for registration in (omar, before):
			registration.db_set("cabin", self.cabin)
		self.assertEqual(self.get(), [self.anna.name])
		for status in ("Pending", "Waitlisted", "Cancelled"):
			self.anna.db_set("status", status)
			self.assertEqual(self.get(), [], status)

	def test_a_counselor_without_a_cabin_has_nobody(self):
		self.place.db_set("cabin", None)
		self.anna.db_set("cabin", None)
		self.assertEqual(self.get(), [])

	def test_a_child_who_must_be_kept_from_the_counselor_is_left_out(self):
		restrict(self.anna.attendee, self.people[COUNSELOR].name)
		self.assertEqual(self.get(), [])


class TestPhoto(StaffAppTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		self.content = self.add_photo(self.ben.attendee)

	def get(self, user: str, person: str) -> bytes:
		frappe.local.response = frappe._dict()
		self.call(user, get_camper_photo, person)
		return frappe.local.response.filecontent

	def test_each_job_gets_the_photo_of_a_camper_of_the_week(self):
		"""Also a counselor of another cabin: the lifeguard writes down the swim level of each camper."""
		for job in JOBS:
			with self.subTest(job):
				self.assertEqual(self.get(self.users[job], self.ben.attendee), self.content)

	def test_the_photo_of_a_staff_member_is_not_for_a_counselor(self):
		person = self.people[COUNSELOR].name
		content = self.add_photo(person)
		self.assertEqual(self.get(self.users[GATE], person), content)
		self.assert_refused(self.users[COUNSELOR], NOT_FOUND, get_camper_photo, person)

	def test_nobody_gets_the_photo_of_someone_who_did_not_register(self):
		"""An adult on the pickup list has a photo too, which only Depart shows."""
		rosa = make_person("Rosa", 60).name
		self.add_photo(rosa)
		for person in (rosa, "CPER-none", ""):
			for job, user in self.users.items():
				with self.subTest(job, person=person):
					self.assert_refused(user, NOT_FOUND, get_camper_photo, person)
		for user in ("Guest", make_user("Camp Family")):
			self.assert_refused(user, NOT_FOUND, get_camper_photo, self.ben.attendee)

	def test_the_photo_is_gone_with_the_place_and_with_the_job(self):
		self.ben.db_set("status", "Cancelled")
		self.assert_refused(self.users[COUNSELOR], NOT_FOUND, get_camper_photo, self.ben.attendee)
		# The family stands at the gate with a place that is cancelled.
		self.assertEqual(self.get(self.users[GATE], self.ben.attendee), self.content)
		for job, check in self.checks.items():
			check.db_set("status", "Not Cleared")
			with self.subTest(job):
				self.assert_refused(self.users[job], NOT_FOUND, get_camper_photo, self.ben.attendee)

	def test_whom_a_restriction_keeps_from_the_child_gets_no_photo(self):
		"""In the words for a camper who does not exist."""
		for job in (COUNSELOR, GATE):
			restrict(self.ben.attendee, self.people[job].name)
			with self.subTest(job):
				self.assert_refused(self.users[job], NOT_FOUND, get_camper_photo, self.ben.attendee)

	def test_the_photo_of_the_family_app_stays_for_the_family(self):
		for user in self.users.values():
			with self.set_user(user):
				self.assertRaises(frappe.PermissionError, get_photo, self.ben.attendee)
