# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Cabin tab: whom a counselor sees and what of them, the headcount, Report Missing and the swim levels."""

from unittest.mock import patch

import frappe
from frappe.desk.query_report import run
from frappe.utils import add_years, getdate, now_datetime
from requests.exceptions import ConnectionError

from campit.accounts import get_address
from campit.cabin_life import get_cabin, get_swim_list, report_missing, save_swim_level
from campit.cmp_camp import alarms, delivery
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR
from campit.cmp_staff.test_duty import NOT_OPEN
from campit.orders import ORDER_KEY
from campit.tests.clock import at
from campit.tests.people import make_household, make_person
from campit.tests.test_orders import make_key
from campit.tests.test_sample_data import make_email_account
from campit.tests.test_staff_app import NOT_FOUND, StaffAppTestCase

INCIDENT = "Cmp Incident"
CAMPER_KEYS = {
	"registration",
	"person",
	"first_name",
	"last_name",
	"age",
	"has_photo",
	"photo_permission",
	"birthday",
	"flags",
	"swim_level",
	"swim_tested_on",
	"place",
}
FLAG_KEYS = {
	"is_confirmed",
	"is_reviewed",
	"has_allergies",
	"allergies",
	"food_allergies",
	"allergy_severity",
	"needs_epinephrine",
	"diet",
	"before_change",
	"staff_note",
	"staff_activity_limits",
	"ask_nurse",
}
FACT = "Zebrafish"


class CabinTestCase(StaffAppTestCase):
	def setUp(self):
		super().setUp()
		self.counselor = self.users[COUNSELOR]

	def get_campers(self) -> list[dict]:
		[week] = self.call(self.counselor, get_cabin)["weeks"]
		return week["campers"]

	def get_names(self) -> list[str]:
		return [camper.first_name for camper in self.get_campers()]

	def get_place(self) -> str:
		[camper] = self.get_campers()
		return camper.place


class TestCabin(CabinTestCase):
	def test_only_a_counselor_with_a_place_of_now(self):
		self.assert_only(COUNSELOR, get_cabin)

	def test_the_campers_of_the_own_cabin_and_nobody_else(self):
		other_week = self.make_running_week("Senior Week")
		guest = self.make_camper("Cora", other_week)
		guest.db_set("cabin", self.cabin)
		waiting = self.make_camper("Dina")
		waiting.db_set({"cabin": self.cabin, "status": "Waitlisted"})
		self.assertEqual(self.get_names(), ["Anna"])
		self.place.db_set("cabin", None)
		self.assertEqual(self.get_names(), [])

	def test_two_camp_weeks_of_now_have_their_own_campers(self):
		second = self.make_running_week("Senior Week")
		place = make_registration(second, self.people[COUNSELOR], selection="Counselor")
		place.db_set("cabin", self.other_cabin)
		self.make_camper("Cora", second).db_set("cabin", self.other_cabin)
		weeks = self.call(self.counselor, get_cabin)["weeks"]
		found = {week["title"]: [camper.first_name for camper in week["campers"]] for week in weeks}
		self.assertEqual(found, {"Junior Week": ["Anna"], "Senior Week": ["Cora"]})

	def test_the_last_day_at_midnight_ends_it(self):
		with at(f"{self.week.end_date} 23:59"):
			self.assertEqual(self.get_names(), ["Anna"])
		with at(f"{self.day(5)} 00:01"):
			self.assert_refused(self.counselor, NOT_OPEN, get_cabin)

	def test_the_answer_has_these_keys_and_no_word_of_the_family(self):
		person = self.anna.attendee
		make_profile(person, conditions=FACT, allergies="Peanuts", emergency_contact_name=FACT)
		make_medication(person, medication_name=FACT)
		mother = make_person("Ruth", 40, primary_phone="555 010 0177", primary_email="ruth@example.com")
		make_household("Testfamily", {mother.name: "Adult", person: "Child"}, address_line1=f"1 {FACT} Lane")
		restrict(person, restricted_name=f"Mr {FACT}", reason=FACT)
		answer = self.call(self.counselor, get_cabin)
		self.assertEqual(answer.keys(), {"weeks", "camp_phone"})
		[week] = answer["weeks"]
		self.assertEqual(week.keys(), {"session", "title", "cabin", "campers"})
		[camper] = week["campers"]
		self.assertEqual(camper.keys(), CAMPER_KEYS)
		self.assertEqual(camper.flags.keys(), FLAG_KEYS)
		self.assertEqual(camper.flags["allergies"], "Peanuts")
		text = frappe.as_json(answer)
		for word in (FACT, "0177", "ruth@", "Lane"):
			self.assertNotIn(word, text)

	def test_a_child_whom_a_restriction_keeps_from_the_counselor_is_not_there(self):
		restrict(self.anna.attendee, self.people[COUNSELOR].name)
		self.assertEqual(self.get_names(), [])
		self.assert_refused(self.counselor, NOT_FOUND, report_missing, [self.anna.name], make_key())
		self.assert_refused(self.counselor, NOT_FOUND, save_swim_level, self.anna.name, "Swimmer")
		self.assertNotIn(
			"Anna", [row.first_name for row in self.call(self.counselor, get_swim_list, self.week.name)]
		)

	def test_a_birthday_in_the_camp_week(self):
		person = frappe.get_doc("Cmp Person", self.anna.attendee)
		for day, birthday in ((1, getdate(self.day(1))), (5, None)):
			person.birth_date = add_years(self.day(day), -9)
			person.save()
			with self.subTest(day=day):
				[camper] = self.get_campers()
				self.assertEqual(camper.birthday, birthday)
		person.db_set("birth_date", None)
		[camper] = self.get_campers()
		self.assertEqual((camper.age, camper.birthday), (None, None))


class TestPlaces(CabinTestCase):
	def test_a_camp_that_does_not_use_arrive_knows_nobody_s_place(self):
		"""The headcount counts everyone then, or a counselor would count nobody."""
		self.assertIsNone(self.get_place())
		stay = make_check_in(self.make_camper("Cora"))
		self.assertEqual(self.get_place(), "not_here")
		stay.save_by_code(status=UNDONE)
		self.assertIsNone(self.get_place())

	def test_where_a_camper_is(self):
		stay = make_check_in(self.anna, arrived_on=f"{self.day(-2)} 15:00")
		self.assertEqual(self.get_place(), "here")

		visit = {"doctype": "Cmp Health Visit", "person": self.anna.attendee, "event": self.week.name}
		visit |= {
			"registration": self.anna.name,
			"visit_on": now_datetime(),
			"complaint": FACT,
			"status": "Open",
		}
		visit = frappe.get_doc(visit)
		visit.flags.ignore_validate = visit.flags.ignore_mandatory = True
		visit.insert()
		self.assertEqual(self.get_place(), "health_center")
		self.assertNotIn(FACT, frappe.as_json(self.get_campers()))
		self.set_switch("enable_health_center", 0)
		self.assertEqual(self.get_place(), "here")
		self.set_switch("enable_health_center", 1)

		stay.status, stay.collected_at = RELEASED, now_datetime()
		stay.save_by_code()
		self.assertEqual(self.get_place(), "left")
		make_check_in(self.anna)
		self.assertEqual(self.get_place(), "health_center", "Back from the dentist")

	def test_a_day_camper_who_went_home_yesterday_comes_today(self):
		self.week.db_set("session_type", "Day Camp Week")
		make_check_in(
			self.anna,
			arrived_on=f"{self.day(-1)} 09:00",
			status=RELEASED,
			collected_at=f"{self.day(-1)} 15:00",
		)
		for moment, place in (
			(f"{self.day(-1)} 23:59", "left"),
			(f"{self.day(0)} 00:01", "not_here"),
			(f"{self.day(0)} 08:00", "not_here"),
		):
			with at(moment):
				self.assertEqual(self.get_place(), place, moment)


class TestReportMissing(CabinTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(INCIDENT)
		frappe.db.delete("Notification Log")
		frappe.db.delete("Email Queue")
		make_email_account()
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "https://sms.example.com")
		self.send_sms = self.enterContext(patch.object(delivery, "send_sms"))
		# Frappe lets no two users have one number.
		self.number = f"555-{frappe.generate_hash(length=8)}"
		frappe.db.set_value("User", self.users[DIRECTOR], "mobile_no", self.number)

	def report(self, missing: list[str] | None = None, key: str | None = None) -> list:
		"""The jobs that wait after the counselor reported Anna or *missing*."""
		with patch("campit.cmp_camp.alarms.frappe.enqueue") as enqueue:
			self.call(self.counselor, report_missing, missing or [self.anna.name], key or make_key())
		return enqueue.call_args_list

	def run_jobs(self, jobs: list) -> list[Exception]:
		"""Run each job as the counselor, as Frappe does, and return what went wrong."""
		problems = []
		for job in jobs:
			# Frappe commits each step of an email.
			with self.set_user(self.counselor), patch.object(frappe.db, "commit"):
				try:
					job.args[0](job.kwargs["reader"], job.kwargs["news"])
				except Exception as error:
					problems.append(error)
		return problems

	def get_told(self) -> dict:
		"""What the director got: notices, emails and texts."""
		director = self.users[DIRECTOR]
		own = {"recipient": get_address(director)}
		emails = frappe.get_all("Email Queue Recipient", filters=own, pluck="parent")
		return {
			"notice": frappe.get_all("Notification Log", filters={"for_user": director}, pluck="title"),
			"email": [frappe.db.get_value("Email Queue", name, "message") for name in emails],
			"text": [call.args[1] for call in self.send_sms.call_args_list if call.args[0] == [self.number]],
		}

	def test_it_is_only_for_the_own_campers_of_a_counselor(self):
		self.assert_only(COUNSELOR, report_missing, [self.anna.name], make_key())
		for registration in (self.ben.name, self.place.name, "CREG-0"):
			for missing in ([registration], [self.anna.name, registration]):
				self.assert_refused(self.counselor, NOT_FOUND, report_missing, missing, make_key())
		self.assert_refused(self.counselor, NOT_FOUND, report_missing, [], make_key())
		self.assertEqual(frappe.db.count(INCIDENT), 0)

	def test_the_incident_is_stored_and_says_who_and_where(self):
		jobs = self.report()
		incident = frappe.get_last_doc(INCIDENT)
		self.assertEqual(
			(incident.incident_type, incident.severity, incident.status, incident.event),
			("Safety", "Urgent", "Open", self.week.name),
		)
		self.assertEqual(incident.reported_by, self.counselor)
		self.assertEqual([row.person for row in incident.persons], [self.anna.attendee])
		self.assertEqual(incident.narrative, f"Missing at the headcount of {self.cabin}.")
		self.assertTrue(all(job.kwargs["enqueue_after_commit"] for job in jobs), "The incident comes first")

	def test_two_missing_campers_sound_one_alarm(self):
		carl = self.make_camper("Carl")
		carl.db_set("cabin", self.cabin)
		jobs = self.report()
		self.assertEqual(len(self.report([self.anna.name, carl.name])), len(jobs))
		people = [row.person for row in frappe.get_last_doc(INCIDENT).persons]
		self.assertEqual(people, [self.anna.attendee, carl.attendee])

	def test_every_camp_manager_hears_of_it_at_once_and_reads_no_name(self):
		jobs = self.report()
		readers = {job.kwargs["reader"] for job in jobs}
		self.assertIn(self.users[DIRECTOR], readers)
		self.assertNotIn(self.counselor, readers)
		self.assertEqual(self.run_jobs(jobs), [])
		told = self.get_told()
		words = "Something urgent has happened at camp. Please open Today."
		self.assertEqual((told["notice"], told["text"]), ([words], [words]))
		self.assertEqual(len(told["email"]), 1)
		self.assertIn("Something urgent has happened at camp", told["email"][0])
		person = frappe.db.get_value("Cmp Person", self.anna.attendee, "full_name")
		for text in (frappe.as_json(told), str(jobs)):
			for word in ("Anna", person, self.anna.name, self.anna.attendee, "issing", self.cabin):
				self.assertNotIn(word, text)

	def test_a_second_tap_stores_one_and_tells_once(self):
		key = make_key()
		self.assertTrue(self.report(key=key))
		self.assertEqual(self.report(key=key), [])
		self.assertEqual(frappe.db.count(INCIDENT), 1)
		self.assertRaises(frappe.ValidationError, self.report, key="short")
		self.assertFalse(ORDER_KEY.fullmatch("short"))

	def test_without_texts_the_notice_and_the_email_still_go(self):
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "")
		self.assertEqual(self.run_jobs(self.report()), [])
		told = self.get_told()
		self.assertEqual(
			{way: len(found) for way, found in told.items()}, {"notice": 1, "email": 1, "text": 0}
		)

	def test_a_text_service_that_is_down_stops_nothing_else(self):
		self.send_sms.side_effect = ConnectionError("down")
		jobs = self.report()
		problems = self.run_jobs(jobs[::-1])
		self.assertEqual({type(problem) for problem in problems}, {ConnectionError})
		told = self.get_told()
		self.assertEqual((len(told["notice"]), len(told["email"])), (1, 1))

	def test_a_mail_server_that_is_down_stops_nothing_else(self):
		queue = "frappe.email.doctype.email_queue.email_queue.EmailQueue.send"
		with patch(queue, side_effect=OSError("down")):
			problems = self.run_jobs(self.report())
		self.assertEqual({type(problem) for problem in problems}, {OSError})
		told = self.get_told()
		self.assertEqual((len(told["notice"]), len(told["text"])), (1, 1))
		self.assertEqual(len(told["email"]), 1, "The queue sends it later")

	def test_a_camp_manager_who_is_a_counselor_can_report_too(self):
		frappe.get_doc("User", self.counselor).add_roles("Camp Manager")
		self.assertEqual(self.run_jobs(self.report()), [])
		self.assertEqual(len(self.get_told()["text"]), 1)

	def test_a_camp_manager_without_a_number_gets_no_text(self):
		frappe.db.set_value("User", self.users[DIRECTOR], "mobile_no", None)
		with patch.object(alarms, "send_text") as send_text:
			with self.set_user(self.counselor):
				alarms.send_mobile_text(self.users[DIRECTOR], "urgent")
		send_text.assert_not_called()


class TestSwimLevels(CabinTestCase):
	def get_list(self) -> list[dict]:
		return self.call(self.counselor, get_swim_list, self.week.name)

	def save(self, registration, level: str) -> None:
		self.call(self.counselor, save_swim_level, registration.name, level)

	def test_only_a_counselor_of_the_camp_week(self):
		self.assert_only(COUNSELOR, get_swim_list, self.week.name)
		self.assert_only(COUNSELOR, save_swim_level, self.anna.name, "Swimmer")
		other_week = self.make_running_week("Senior Week")
		cora = self.make_camper("Cora", other_week)
		self.assert_refused(self.counselor, NOT_FOUND, get_swim_list, other_week.name)
		for registration in (cora.name, self.place.name, "CREG-0"):
			self.assert_refused(self.counselor, NOT_FOUND, save_swim_level, registration, "Swimmer")

	def test_a_lifeguard_without_a_cabin_tests_everyone(self):
		self.place.db_set("cabin", None)
		self.make_camper("Dina", status="Confirmed").db_set("status", "Waitlisted")
		rows = self.get_list()
		self.assertEqual([row.first_name for row in rows], ["Anna", "Ben"])
		self.assertEqual(
			rows[0].keys(), {"registration", "person", "first_name", "last_name", "has_photo", "swim_level"}
		)
		self.save(self.anna, "Swimmer")
		self.assertEqual([row.first_name for row in self.get_list()], ["Ben", "Anna"], "Not tested first")

	def test_a_level_is_kept_with_its_day_and_can_be_taken_back(self):
		modified = frappe.db.get_value("Cmp Registration", self.anna.name, "modified")
		self.save(self.anna, "Beginner")
		[camper] = self.get_campers()
		self.assertEqual((camper.swim_level, camper.swim_tested_on), ("Beginner", getdate()))
		self.assertEqual(frappe.db.get_value("Cmp Registration", self.anna.name, "modified"), modified)
		self.save(self.anna, "")
		[camper] = self.get_campers()
		self.assertEqual((camper.swim_level, camper.swim_tested_on), ("", None))
		self.assertRaises(frappe.ValidationError, self.save, self.anna, "Olympic")

	def test_the_level_of_last_season_is_not_one_of_now(self):
		last_year = self.make_running_week("Last Year", -400, -394)
		before = make_registration(
			last_year, frappe.get_doc("Cmp Person", self.anna.attendee), override_reason="Last year"
		)
		before.db_set({"swim_level": "Swimmer", "swim_tested_on": last_year.start_date})
		[camper] = self.get_campers()
		self.assertFalse(camper.swim_level or camper.swim_tested_on)
		self.assertFalse(self.get_list()[0].swim_level)


class TestAttendance(CabinTestCase):
	def get_days(self) -> dict[str, list]:
		"""{camper: what the report has for each day of the camp week until today}, and the total row."""
		report = self.call(self.users[DIRECTOR], run, "Camp Attendance", filters={"session": self.week.name})
		*rows, total = report["result"]
		days = [column["fieldname"] for column in report["columns"] if column["fieldname"].startswith("day_")]
		found = {row["_attendee_link_title"].split()[0]: [row.get(day) for day in days] for row in rows}
		self.assertEqual([row["days"] for row in rows], [sum(filter(None, day)) for day in found.values()])
		return {**found, "Total": total[2:]}

	def test_a_camper_who_stays_the_night_counts_on_every_day_from_the_first_to_the_last(self):
		make_check_in(self.anna, arrived_on=f"{self.day(-2)} 15:00")
		left = {"status": RELEASED, "collected_at": f"{self.day(-1)} 18:00"}
		make_check_in(self.ben, arrived_on=f"{self.day(-2)} 15:00", **left)
		undone = self.make_camper("Cora")
		make_check_in(undone, status="Undone")
		self.assertEqual(
			self.get_days(),
			{
				"Anna": [1, 1, 1],
				"Ben": [1, 1, None],
				"Cora": [None, None, None],
				"Total": [2, 2, 1, 5],
			},
		)

	def test_a_day_camper_counts_only_on_days_with_a_check_in(self):
		self.week.db_set("session_type", "Day Camp Week")
		make_check_in(
			self.anna,
			arrived_on=f"{self.day(-2)} 09:00",
			status=RELEASED,
			collected_at=f"{self.day(-2)} 15:00",
		)
		make_check_in(self.anna, arrived_on=f"{self.day(0)} 00:00")
		# Nobody released Ben, and he did not come again.
		make_check_in(self.ben, arrived_on=f"{self.day(-2)} 09:00")
		self.assertEqual(
			self.get_days(), {"Anna": [1, None, 1], "Ben": [1, None, None], "Total": [2, "", 1, 3]}
		)

	def test_a_camp_week_that_has_not_begun_has_no_day(self):
		later = self.make_running_week("Later", 5, 9)
		self.make_camper("Dina", later)
		report = self.call(self.users[DIRECTOR], run, "Camp Attendance", filters={"session": later.name})
		self.assertEqual([column["fieldname"] for column in report["columns"]], ["attendee", "cabin", "days"])
		self.assertEqual(report["result"][0]["days"], 0)

	def test_the_swim_levels_by_cabin(self):
		self.anna.db_set({"swim_level": "Swimmer", "swim_tested_on": getdate()})
		self.make_camper("Cora")
		report = self.call(self.users[DIRECTOR], run, "Camp Swim Levels", filters={"session": self.week.name})
		rows = [(row["cabin"], row["swim_level"], row["swim_tested_on"]) for row in report["result"]]
		by_cabin = sorted(
			[(self.cabin, "Swimmer", getdate()), (self.other_cabin, "Not Tested", None)],
			key=lambda row: row[0],
		)
		self.assertEqual(rows, [*by_cabin, (None, "Not Tested", None)])
