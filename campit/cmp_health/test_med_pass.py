# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Med Pass: when a medicine is due, one dose for each pass, corrections, the count and the job."""

from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe import client
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import (
	GIVEN,
	HELD,
	MISSED,
	NOT_NEEDED,
	REFUSED,
)
from campit.cmp_health.doses import get_last
from campit.cmp_health.med_pass import correct_dose, get_pass, record_dose, write_missed_doses
from campit.cmp_health.medicines import give_back, stop, take_over
from campit.cmp_health.passes import get_due, get_pass_times, is_late
from campit.cmp_health.test_medicines import HealthTestCase
from campit.cmp_staff.duty import NURSE
from campit.tests.clock import at
from campit.tests.logs import empty_log, get_rows
from campit.tests.people import make_person, make_user

DOSE = "Cmp Medication Dose"
MEALS = {"at_breakfast": 1, "at_lunch": 1, "at_dinner": 1, "at_bedtime": 1}


class MedPassTestCase(HealthTestCase):
	def due(self, first: int = 0, last: int = 0, **values) -> list[tuple[int, str]]:
		"""[(day from today, pass)] of what is due from the day *first* to the day *last*."""
		found = get_due(self.moment("00:00", first), self.moment("23:59", last), **values)
		return [((slot.day - getdate(self.day(0))).days, slot.pass_time) for slot in found]

	def record(self, copy: Document, pass_time: str = "Breakfast", days: int = 0, **values) -> dict:
		return self.nurse_does(record_dose, copy.name, self.day(days), pass_time, **values)

	def refuse_dose(self, words: str, copy: Document, pass_time: str = "Breakfast", days: int = 0, **values):
		return self.refuse(words, record_dose, copy.name, self.day(days), pass_time, **values)

	def get_doses(self, copy: Document) -> list[str]:
		return [row.status for row in get_last({"medication": copy.name})]

	def change_times(self, moment: datetime | None = None, **times) -> None:
		"""The office types other times into the settings, now or at *moment*."""
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		with at(moment or now_datetime()):
			frappe.get_doc("Cmp Settings").update(times).save()

	def due_on(self, first: int, last: int) -> list[datetime]:
		return [slot.due_on for slot in get_due(self.moment("00:00", first), self.moment("23:59", last))]

	def run_job(self) -> None:
		"""Its commit would keep what this test makes."""
		with patch.object(frappe.db, "commit"):
			write_missed_doses()


class TestDue(MedPassTestCase):
	def test_from_the_first_dose_at_camp_at_each_pass(self):
		self.make_copy(first="12:00", **MEALS)
		self.arrive()
		self.assertEqual(
			self.due(0, 1),
			[
				(0, "Lunch"),
				(0, "Dinner"),
				(0, "Bedtime"),
				*((1, name) for name in ("Breakfast", "Lunch", "Dinner", "Bedtime")),
			],
		)

	def test_an_own_time_is_a_pass_too(self):
		self.make_copy(at_dinner=1, other_time="10:30")
		self.arrive()
		self.assertEqual(self.due(), [(0, "10:30"), (0, "Dinner")])

	def test_only_while_the_camper_is_here_or_comes_back_on_that_day(self):
		self.make_copy(**MEALS)
		self.assertEqual(self.due(), [], "Not here yet")
		check_in = self.arrive(time="07:00")
		self.release(check_in, "17:00")
		self.assertEqual(self.due(0, 1), [(0, "Breakfast"), (0, "Lunch")], "They left before dinner")

		check_in.save_by_code(collected_at=self.moment("11:00"))
		self.arrive(time="14:00")
		self.assertEqual(self.due()[:2], [(0, "Breakfast"), (0, "Lunch")], "Back from the dentist at two")

	def test_who_arrives_after_breakfast_gets_what_the_nurse_chose(self):
		self.make_copy(first="12:00", at_breakfast=1, at_lunch=1)
		self.arrive(time="09:00")
		self.assertEqual(self.due(), [(0, "Lunch"), (0, "Dinner")])

	def test_who_was_at_home_over_night_had_the_doses_there(self):
		self.make_copy(first="18:00", first_dose_on=self.moment("18:00", -2), **MEALS)
		self.release(self.arrive(days=-2), "10:00", -1)
		self.arrive(time="15:00")
		self.assertEqual(self.due(-1, 0), [(-1, "Breakfast"), (0, "Dinner"), (0, "Bedtime")])
		with at(self.moment("23:00")):
			self.run_job()
		self.assertEqual(frappe.db.count(DOSE, {"registration": self.anna.name, "dose_date": self.day(0)}), 0)

	def test_the_dose_that_the_nurse_chose_waits_for_who_comes_later(self):
		"""And so does every pass after it, however late somebody writes down the arrival."""
		self.make_copy(first="12:00", **MEALS)
		self.arrive(time="18:30")
		self.assertEqual(self.due(), [(0, "Lunch"), (0, "Dinner"), (0, "Bedtime")])

	def test_until_it_is_stopped_or_goes_home(self):
		copy = self.make_copy(**MEALS)
		self.arrive()
		with at(self.moment("12:30")):
			self.nurse_does(stop, copy.name, "Rash")
		self.assertEqual(self.due(0, 1), [(0, "Breakfast"), (0, "Lunch")])
		with at(self.moment("10:00")):
			self.nurse_does(give_back, self.make_copy(at_breakfast=1).name)
		self.assertEqual(self.due(0, 1), [(0, "Breakfast"), (0, "Breakfast"), (0, "Lunch")])

	def test_a_refused_one_and_one_that_the_camper_carries_are_never_due(self):
		self.arrive()
		self.make_copy(status="Refused")
		self.make_copy(self_carry=1)
		self.make_copy(at_dinner=0, is_prn=1, prn_instructions="Hives", first_dose_on=None)
		self.assertEqual(self.due(), [])

	def test_at_a_day_camp_only_within_its_hours(self):
		hours = {"session_type": "Day Camp Week", "start_time": "08:30", "end_time": "16:00"}
		omar = self.make_camper("Omar", self.make_running_week("Day Camp", 0, 4, **hours))
		self.make_copy(omar, **MEALS, other_time="08:45")
		self.arrive(omar, "09:00")
		self.assertEqual(
			self.due(0, 1), [(0, "08:45"), (0, "Lunch")], "They go home, and nobody knows of tomorrow"
		)

	def test_a_day_camp_without_hours_goes_by_the_check_in(self):
		omar = self.make_camper(
			"Omar", self.make_running_week("Day Camp", 0, 4, session_type="Day Camp Week")
		)
		self.make_copy(omar, **MEALS)
		self.release(self.arrive(omar, "09:00"), "16:00")
		self.assertEqual(self.due(), [(0, "Lunch")])

		self.make_copy(omar, first="08:00", at_dinner=0, at_breakfast=1)
		self.assertEqual(self.due(), [(0, "Breakfast"), (0, "Lunch")], "What the nurse chose")

	def test_a_day_camp_five_weeks_in_a_row_and_the_next_summer(self):
		person = make_person("Omar", 9)
		for number in range(5):
			first = number * 7 - 28
			week = self.make_running_week(
				f"Day Camp {number}", first, first + 4, session_type="Day Camp Week"
			)
			omar = make_registration(week, person, override_reason="Yes")
			self.make_copy(omar, first_dose_on=self.moment("12:00", first), at_dinner=0, at_lunch=1)
			for day in range(first, min(first + 5, 1)):
				self.release(self.arrive(omar, "09:00", day), "16:00", day)
		days = [day for day, _name in self.due(-28, 0)]
		self.assertEqual(days, [day for day in range(-28, 1) if day % 7 < 5])
		self.assertEqual(self.due(300, 365), [], "Nobody gave it back")

	def test_a_new_time_in_the_settings_moves_the_pass_and_not_the_first_dose(self):
		"""The nurse has chosen the dinner of tomorrow, by the time that it had then."""
		self.make_copy(first_dose_on=self.moment("18:00", 1), **MEALS)
		self.arrive()
		for time in ("17:30", "19:00"):
			self.change_times(dinner_time=time)
			self.assertEqual(self.due(0, 1), [(1, "Dinner"), (1, "Bedtime")], time)

	def test_every_dose_of_a_weekend_between_two_camp_weeks(self):
		"""Anna stays from Friday to Monday, and the gate checks her in to the next camp week on Sunday at two."""
		first, second = (
			self.make_running_week("First Week", -8, -1),
			self.make_running_week("Second Week", 0, 4),
		)
		anna = self.make_camper("Anna", first)
		following = make_registration(
			second, frappe.get_doc("Cmp Person", anna.attendee), override_reason="Yes"
		)
		row = make_medication(anna.attendee, at_breakfast=1)
		copy = self.make_copy(
			anna, first_dose_on=self.moment("18:00", -8), at_breakfast=1, family_medication=row.name
		)
		check_in = self.arrive(anna, "15:00", -8)
		self.release(check_in, "14:00")
		self.arrive(following, "14:00")
		with at(self.moment("14:05")):
			[new] = self.nurse_does(take_over, following.name)
		found = [
			(slot.medicine.name == new, (slot.day - getdate(self.day(0))).days, slot.pass_time)
			for slot in get_due(self.moment("00:00", -2), self.moment("23:59", 1))
			if slot.person == anna.attendee
		]
		expected = [(False, day, name) for day in (-2, -1) for name in ("Breakfast", "Dinner")]
		expected += [
			(False, 0, "Breakfast"),
			(True, 0, "Dinner"),
			(True, 1, "Breakfast"),
			(True, 1, "Dinner"),
		]
		self.assertEqual(found, expected)

		with at(self.moment("14:10")):
			late = self.nurse_does(get_pass)["late"]
			self.assertEqual(
				[(dose["medication"], dose["pass_time"]) for dose in late],
				[(copy.name, "Dinner"), (copy.name, "Breakfast")],
			)
			self.record(copy, given_on=str(self.moment("08:10")))
		self.assertEqual(
			self.get_doses(copy), [GIVEN], "The first camp week is over, and its last dose still counts"
		)


class TestRecord(MedPassTestCase):
	def setUp(self):
		super().setUp()
		self.copy = self.make_copy(count=5, at_breakfast=1)
		self.arrive()

	def test_one_tap_gives_one_dose(self):
		with at(self.moment("08:05")):
			answer = self.record(self.copy)
			self.assertEqual(self.record(self.copy), answer, "A second tap")
		dose = frappe.get_doc(DOSE, answer["recorded"]["dose"])
		self.assertEqual(
			(
				dose.status,
				dose.given_on,
				dose.given_by,
				dose.count_used,
				dose.due_on,
				dose.person,
				dose.event,
			),
			(GIVEN, self.moment("08:05"), self.nurse, 1, self.moment("08:00"), self.person, self.week.name),
		)
		self.assertEqual(
			(dose.medication_name, dose.dose, dose.registration), ("Cetirizine", "1 tablet", self.anna.name)
		)
		self.assertEqual((answer["count_left"], self.copy.reload().count_left), (4, 4))

	def test_a_second_nurse_reads_who_was_first(self):
		with at(self.moment("08:05")):
			self.record(self.copy)
			self.nurse = make_user("Camp Nurse")
			for values in ({}, {"status": REFUSED, "reason": "She did not want it"}):
				answer = self.refuse_dose("Phoebe Testfamily recorded this at .*: Given", self.copy, **values)
				self.assertEqual(
					(answer.recorded["status"], answer.recorded["by"]), (GIVEN, "Phoebe Testfamily")
				)
		self.assertEqual((self.get_doses(self.copy), self.copy.reload().count_left), ([GIVEN], 4))

	def test_a_new_breakfast_time_between_two_taps_gives_no_second_dose(self):
		with at(self.moment("08:05")):
			first = self.record(self.copy)
			self.set_switch("breakfast_time", "08:30")
			self.assertEqual(self.record(self.copy), first)
		self.assertEqual(self.get_doses(self.copy), [GIVEN])

	def test_all_but_given_need_a_reason_and_take_nothing_from_the_count(self):
		with at(self.moment("08:05")):
			for number, status in enumerate((REFUSED, HELD, NOT_NEEDED)):
				copy = self.make_copy(count=5, at_breakfast=1, medication_name=f"Medicine {number}")
				self.refuse_dose("Write down why", copy, status=status)
				answer = self.record(copy, status=status, reason="Fever")
				self.assertEqual((answer["recorded"]["status"], answer["recorded"]["why"]), (status, "Fever"))
				self.assertEqual((answer["recorded"]["given_on"], answer["count_left"]), (None, 5))
			self.refuse_dose("Choose what happened", self.copy, status=MISSED)

	def test_the_real_time_of_a_dose_that_was_written_down_later(self):
		with at(self.moment("11:05")):
			for time, words in ((("11:30", 0), "in the future"), (("07:00", -1), "too long ago")):
				self.refuse_dose(words, self.copy, given_on=str(self.moment(*time)))
			answer = self.record(self.copy, given_on=str(self.moment("08:04")))
		self.assertEqual(answer["recorded"]["given_on"], self.moment("08:04"))

	def test_the_phone_of_the_nurse_is_a_little_fast(self):
		with at(self.moment("08:05")):
			answer = self.record(self.copy, given_on=str(self.moment("08:07")))
		self.assertEqual(answer["recorded"]["given_on"], self.moment("08:05"))

	def test_before_the_pass_opens_it_asks_once(self):
		with at(self.moment("16:59")):
			self.assertEqual(self.refuse_dose("has not begun yet", self.copy, "Dinner").asks, "early")
			self.assertEqual(self.get_doses(self.copy), [])
			self.record(self.copy, "Dinner", confirmed=True)
		with at(self.moment("07:00", 1)):
			self.record(self.copy, "Breakfast", 1)
		self.assertEqual(self.get_doses(self.copy), [GIVEN, GIVEN])

	def test_only_what_is_due(self):
		with at(self.moment("08:05")):
			self.refuse_dose("not due at this pass", self.copy, "Lunch")
			self.refuse_dose("day of the last week", self.copy, days=2)
			self.refuse_dose("day of the last week", self.copy, days=-8)
			self.refuse_dose("not due at this pass", self.copy, days=-1)

	def test_a_stopped_medicine_takes_no_dose(self):
		with at(self.moment("08:30")):
			self.nurse_does(stop, self.copy.name, "Rash")
			self.refuse_dose("was stopped", self.copy)
			self.record(self.copy, given_on=str(self.moment("08:02")))
		with at(self.moment("17:30")):
			self.refuse_dose("not due at this pass", self.copy, "Dinner")

	def test_a_dose_of_an_earlier_day_needs_its_time(self):
		"""Now would be wrong, and the next dose would seem to come too early."""
		self.copy.db_set("first_dose_on", self.moment("08:00", -1))
		self.release(self.arrive(days=-1), "22:00", -1)
		with at(self.moment("07:00")):
			answer = self.refuse_dose("When did the camper get it", self.copy, days=-1)
			self.assertEqual(answer.asks, "given_on")
			dose = self.record(self.copy, days=-1, given_on=str(self.moment("08:10", -1)))["recorded"]
			self.assertEqual(dose["given_on"], self.moment("08:10", -1))
			dose = self.nurse_does(correct_dose, dose["dose"], MISSED, None, "The other child")["recorded"]
			again = (dose["dose"], GIVEN, None, "It was right")
			self.assertEqual(self.refuse("When did", correct_dose, *again).asks, "given_on")
		self.assertEqual(self.copy.reload().count_left, 5)

	def test_after_the_camp_week_the_refusal_says_why(self):
		week = self.make_running_week("Old Week", -9, -3)
		omar = self.make_camper("Omar", week)
		copy = self.make_copy(omar, first_dose_on=self.moment("08:00", -5), at_breakfast=1)
		self.refuse_dose("The camp week is over", copy, days=-3)

	def test_shortly_before_midnight_and_shortly_after(self):
		"""A pass at 23:30. Its dose belongs to the day of the pass, whenever it is given."""
		copy = self.make_copy(at_dinner=0, other_time="23:30")
		self.arrive_yesterday(copy)
		with at(self.moment("00:10")):
			late = self.nurse_does(get_pass, self.day(-1), "23:30")["late"]
			[dose] = [dose for dose in late if dose["medication"] == copy.name]
			self.assertEqual((str(dose["day"]), dose["recorded"]), (self.day(-1), None))
			self.record(copy, "23:30", -1)
		with at(self.moment("23:50")):
			self.record(copy, "23:30")
		rows = get_last({"medication": copy.name})
		self.assertEqual(
			[(str(row.dose_date), row.given_on) for row in rows],
			[(self.day(-1), self.moment("00:10")), (self.day(0), self.moment("23:50"))],
		)

	def arrive_yesterday(self, copy: Document) -> None:
		copy.db_set("first_dose_on", self.moment("23:30", -1))
		frappe.db.set_value(
			"Cmp Check In", {"registration": self.anna.name}, "arrived_on", self.moment("20:00", -1)
		)

	def test_nobody_changes_a_dose_by_hand(self):
		with at(self.moment("08:05")):
			name = self.record(self.copy)["recorded"]["dose"]
		new = {**frappe.get_doc(DOSE, name).as_dict(), "name": None, "dose_key": "x"}
		for user in (self.nurse, "Administrator"):
			for method, *args in ((client.set_value, DOSE, name, "status", MISSED), (client.insert, new)):
				with self.subTest(user, method=method.__name__), self.assertRaises(frappe.PermissionError):
					self.call(user, method, *args)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc(DOSE, name)

	def test_only_the_nurse_while_the_health_center_is_on(self):
		with at(self.moment("08:05")):
			dose = self.record(self.make_copy(at_breakfast=1))["recorded"]["dose"]
			for method, *args in (
				(get_pass,),
				(record_dose, self.copy.name, self.day(0), "Breakfast"),
				(correct_dose, dose, MISSED, None, "The other child"),
			):
				with self.subTest(method.__name__):
					self.assert_only(NURSE, method, *args)
					self.set_switch("enable_health_center", 0)
					words = "This is not open to you right now. Please ask the camp office."
					self.assert_refused(self.nurse, words, method, *args)
					self.set_switch("enable_health_center", 1)
			with self.assertRaisesRegex(frappe.PermissionError, "We can't find this camper"):
				self.nurse_does(record_dose, "CMED-404", self.day(0), "Breakfast")


class TestCount(MedPassTestCase):
	def setUp(self):
		super().setUp()
		self.arrive()

	def give(self, count, **values) -> dict:
		copy = self.make_copy(count=count, at_breakfast=1, **values)
		with at(self.moment("08:05")):
			return copy, self.record(copy)

	def test_half_a_tablet(self):
		copy, answer = self.give(1.5, count_per_dose=0.5)
		self.assertEqual((answer["count_left"], copy.reload().count_received), (1, 1.5))

	def test_no_count_asks_nothing(self):
		copy, answer = self.give(None)
		self.assertEqual((answer["count_left"], copy.reload().count_left), (None, 0))

	def test_the_last_ones_ask_for_a_new_count_and_never_go_below_nothing(self):
		copy = self.make_copy(count=0.5, at_breakfast=1)
		with at(self.moment("08:05")):
			self.assertEqual(self.refuse_dose("Not enough is left", copy).asks, "count")
			self.assertEqual(self.refuse_dose("Not enough is left", copy, new_count=0.5).asks, "count")
			self.assertEqual((self.get_doses(copy), copy.reload().count_left), ([], 0.5))
			self.refuse_dose("Type how many", copy, new_count="some")
			answer = self.record(copy, new_count=3)
			self.assertEqual((answer["count_left"], self.record(copy)["count_left"]), (2, 2))
		self.record_refused(copy)

	def record_refused(self, copy: Document) -> None:
		"""Nothing is taken for a dose that nobody swallowed."""
		copy.db_set("count_left", 0)
		with at(self.moment("18:05")):
			self.record(copy, "Dinner", status=REFUSED, reason="Asleep")
		self.assertEqual(copy.reload().count_left, 0)

	def test_a_correction_gives_back_and_takes_again(self):
		copy, answer = self.give(5)
		with at(self.moment("08:20")):
			answer = self.nurse_does(
				correct_dose, answer["recorded"]["dose"], REFUSED, None, "She spat it out"
			)
			self.assertEqual((answer["count_left"], answer["recorded"]["why"]), (5, "She spat it out"))
			answer = self.nurse_does(correct_dose, answer["recorded"]["dose"], GIVEN, None, "She took it")
			self.assertEqual(answer["count_left"], 4)
			self.nurse_does(give_back, copy.name)
			answer = self.nurse_does(correct_dose, answer["recorded"]["dose"], REFUSED, None, "She did not")
		self.assertEqual((copy.reload().count_left, copy.count_returned), (4, 4), "It is at home")


class TestCorrect(MedPassTestCase):
	def setUp(self):
		super().setUp()
		self.arrive()
		self.copy = self.make_copy(count=5, at_breakfast=1)

	def test_the_old_row_stays_and_the_last_one_counts(self):
		with at(self.moment("08:05")):
			first = self.record(self.copy)["recorded"]["dose"]
		with at(self.moment("09:00")):
			self.refuse("Write down why", correct_dose, first, GIVEN, None, "")
			second = self.nurse_does(correct_dose, first, GIVEN, str(self.moment("08:30")), "Wrong time")
			again = self.nurse_does(correct_dose, first, GIVEN, str(self.moment("08:30")), "Wrong time")
			self.assertEqual(again["recorded"]["dose"], second["recorded"]["dose"], "A second tap")
			answer = self.refuse("recorded this", correct_dose, first, MISSED, None, "The other child")
			self.assertEqual(answer.recorded["dose"], second["recorded"]["dose"])
			self.nurse_does(correct_dose, second["recorded"]["dose"], MISSED, None, "The other child")
		self.assertEqual(frappe.db.count(DOSE, {"medication": self.copy.name}), 3)
		self.assertEqual(
			frappe.db.get_value(DOSE, first, ["status", "given_on"]), (GIVEN, self.moment("08:05"))
		)
		[last] = get_last({"medication": self.copy.name})
		self.assertEqual(
			(last.status, last.pass_time, last.correction_reason), (MISSED, "Breakfast", "The other child")
		)
		self.assertEqual(self.copy.reload().count_left, 5)

	def test_a_dose_that_was_corrected_away_is_not_given_with_one_tap(self):
		"""Another nurse has looked at it. Whoever knows better corrects it again."""
		with at(self.moment("08:05")):
			dose = self.record(self.copy)["recorded"]["dose"]
			self.nurse_does(correct_dose, dose, MISSED, None, "The other child")
			self.refuse_dose("recorded this at .*: Missed", self.copy)


class TestBeforeTheArrival(MedPassTestCase):
	"""Anna came at five in the afternoon, and somebody wrote it down on the next morning."""

	def setUp(self):
		super().setUp()
		self.copy = self.make_copy(
			count=5, first_dose_on=self.moment("18:00", -1), at_breakfast=1, at_bedtime=1
		)
		self.arrived = self.arrive(time="07:30")

	def test_nobody_waits_for_a_dose_from_before(self):
		self.assertEqual(self.due(-1, 0), [(0, "Breakfast"), (0, "Dinner"), (0, "Bedtime")])
		with at(self.moment("07:45")):
			self.run_job()
			answer = self.nurse_does(get_pass, self.day(-1), "Bedtime")
		self.assertEqual((self.get_doses(self.copy), answer["late"], answer["cabins"]), ([], [], []))
		self.assertEqual([found["to_give"] for found in answer["passes"]], [0, 0])
		[dose] = answer["before_arrival"]
		self.assertEqual((dose["pass_time"], dose["came_on"]), ("Bedtime", self.moment("07:30")))

	def test_the_nurse_writes_down_that_she_gave_it(self):
		with at(self.moment("07:45")):
			answer = self.refuse_dose("here since .* at camp", self.copy, "Bedtime", -1)
			self.assertEqual(answer.asks, "before_arrival")
			answer = self.refuse_dose("When did the camper get it", self.copy, "Bedtime", -1, confirmed=True)
			self.assertEqual((answer.asks, self.get_doses(self.copy)), ("given_on", []))
			given = {"given_on": str(self.moment("21:05", -1)), "confirmed": True}
			answer = self.record(self.copy, "Bedtime", -1, **given)
			self.assertEqual(
				(answer["recorded"]["given_on"], answer["count_left"]), (self.moment("21:05", -1), 4)
			)
			answer = self.nurse_does(get_pass, self.day(-1), "Bedtime")
		self.assertEqual((len(answer["cabins"]), answer["before_arrival"]), (1, []))
		self.assertEqual(self.due(-1, -1), [(-1, "Bedtime")], "In the reports too")

	def test_on_the_day_of_the_arrival_now_is_not_the_time_either(self):
		self.arrived.db_set("arrived_on", self.moment("18:30"))
		with at(self.moment("19:00")):
			self.assertEqual(self.refuse_dose("at camp", self.copy, "Dinner").asks, "before_arrival")
			self.assertEqual(self.refuse_dose("When", self.copy, "Dinner", confirmed=True).asks, "given_on")


class TestScreen(MedPassTestCase):
	def test_what_stands_on_a_card(self):
		make_profile(
			self.person,
			has_allergies="Yes",
			food_allergies="Peanuts",
			allergy_severity="Severe",
			needs_epinephrine="Yes",
		)
		self.arrive(days=-2)
		copy = self.make_copy(
			count=5,
			first_dose_on=self.moment("08:00", -1),
			at_breakfast=1,
			route="By Mouth",
			instructions="With milk",
		)
		with at(self.moment("08:07", -1)):
			self.record(copy, days=-1)
		with at(self.moment("07:30")):
			answer = self.nurse_does(get_pass)
		self.assertEqual((answer["pass_time"], str(answer["day"])), ("Breakfast", self.day(0)))
		self.assertEqual(
			[(row["pass_time"], row["to_give"], row["is_open"]) for row in answer["passes"]],
			[("Breakfast", 1, True), ("Dinner", 1, False)],
		)
		[cabin] = answer["cabins"]
		[dose] = cabin["doses"]
		shown = {
			key: dose[key]
			for key in (
				"medication_name",
				"dose",
				"route",
				"instructions",
				"count_left",
				"last_given",
				"recorded",
				"is_here",
			)
		}
		self.assertEqual(
			shown,
			{
				"medication_name": "Cetirizine",
				"dose": "1 tablet",
				"route": "By Mouth",
				"instructions": "With milk",
				"count_left": 4,
				"last_given": self.moment("08:07", -1),
				"recorded": None,
				"is_here": True,
			},
		)
		person = answer["people"][self.person]
		self.assertEqual(
			(person["name"], person["food_allergies"], person["needs_epinephrine"]),
			("Anna Testfamily", "Peanuts", True),
		)

	def test_the_pass_of_this_hour_and_what_is_late_on_top(self):
		self.arrive(days=-2)
		copy = self.make_copy(
			first_dose_on=self.moment("12:00", -1), at_dinner=0, **{"at_lunch": 1, "at_bedtime": 1}
		)
		found = {}
		for time in ("10:30", "12:59", "13:01", "20:30", "23:30"):
			with at(self.moment(time)):
				answer = self.nurse_does(get_pass)
				late = [(str(dose["day"]) == self.day(0), dose["pass_time"]) for dose in answer["late"]]
				found[time] = (answer["pass_time"], late, len(answer["cabins"]))
		yesterday, before = (False, "Bedtime"), (False, "Lunch")
		self.assertEqual(
			found,
			{
				"10:30": ("Lunch", [before, yesterday], 1),
				"12:59": ("Lunch", [yesterday], 1),
				"13:01": ("Bedtime", [yesterday, (True, "Lunch")], 1),
				"20:30": ("Bedtime", [yesterday, (True, "Lunch")], 1),
				"23:30": ("Bedtime", [(True, "Lunch"), (True, "Bedtime")], 0),
			},
		)
		with at(self.moment("13:30")):
			self.record(copy, "Lunch")
			self.assertEqual(len(self.nurse_does(get_pass)["late"]), 1)

	def test_a_dose_of_the_late_evening_stays_on_the_screen_after_midnight(self):
		self.arrive(days=-1)
		copy = self.make_copy(first_dose_on=self.moment("23:30", -1), at_dinner=0, other_time="23:30")
		with at(self.moment("00:05")):
			[late] = self.nurse_does(get_pass)["late"]
			self.assertEqual((late["medication"], late["pass_time"]), (copy.name, "23:30"))
			self.record(copy, "23:30", days=-1)
			self.assertEqual(self.nurse_does(get_pass)["late"], [])

	def test_it_says_how_many_have_a_medicine_that_waits_on_arrivals(self):
		row = make_medication(self.person)
		self.assertEqual(self.nurse_does(get_pass)["not_accepted"], 0, "Not here yet")
		self.arrive()
		make_medication(self.person, medication_name="Ibuprofen")
		self.assertEqual(self.nurse_does(get_pass)["not_accepted"], 1)
		self.make_copy(family_medication=row.name)
		self.assertEqual(self.nurse_does(get_pass)["not_accepted"], 1)

	def test_one_row_in_the_access_log_without_a_value(self):
		self.arrive()
		self.make_copy(at_breakfast=1)
		empty_log("Access Log")
		with at(self.moment("08:05")):
			self.nurse_does(get_pass)
		[log] = get_rows("Access Log")
		self.assertEqual((log.user, log.method), (self.nurse, "campit.cmp_health.med_pass.get_pass"))
		self.assertIn(self.week.name, log.filters)
		for word in ("Cetirizine", self.person, "Anna"):
			self.assertNotIn(word, frappe.as_json(log))


class TestJob(MedPassTestCase):
	def setUp(self):
		super().setUp()
		self.copy = self.make_copy(count=5, first_dose_on=self.moment("08:00", -2), at_breakfast=1)

	def test_six_hours_after_the_pass_and_only_once(self):
		self.arrive()
		self.copy.db_set("first_dose_on", self.moment("08:00"))
		for time, doses in (("13:55", []), ("14:05", [MISSED]), ("14:10", [MISSED])):
			with at(self.moment(time)):
				self.run_job()
				self.assertEqual(self.get_doses(self.copy), doses, time)
		[row] = get_last({"medication": self.copy.name})
		self.assertEqual((row.given_by, row.pass_time, row.count_used), (None, "Breakfast", 0))
		self.assertEqual(self.copy.reload().count_left, 5)

	def test_after_two_nights_without_it_nothing_is_lost(self):
		self.arrive(days=-2)
		with at(self.moment("08:05", -1)):
			self.record(self.copy, days=-1)
		with at(self.moment("09:00")):
			self.run_job()
		rows = [
			(str(row.dose_date), row.pass_time, row.status)
			for row in get_last({"medication": self.copy.name})
		]
		self.assertEqual(
			sorted(rows),
			[
				(self.day(-2), "Breakfast", MISSED),
				(self.day(-2), "Dinner", MISSED),
				(self.day(-1), "Breakfast", GIVEN),
				(self.day(-1), "Dinner", MISSED),
			],
		)

	def test_it_writes_nothing_for_who_is_at_home_or_not_here_yet_and_for_what_was_stopped(self):
		with at(self.moment("23:00")):
			self.run_job()
			self.assertEqual(self.get_doses(self.copy), [], "Not here yet")
		self.release(self.arrive(time="07:30", days=-1), "17:00", -1)
		stopped = self.make_copy(
			at_dinner=0, at_breakfast=1, stopped_on=self.moment("07:00"), status="Stopped"
		)
		self.arrive(time="07:30")
		with at(self.moment("23:00")):
			self.run_job()
		days = {str(row.dose_date) for row in get_last({"medication": self.copy.name})}
		self.assertEqual(days, {self.day(-1), self.day(0)})
		self.assertEqual(self.get_doses(stopped), [])

	def test_nothing_while_the_health_center_is_off(self):
		self.arrive(days=-2)
		self.set_switch("enable_health_center", 0)
		self.run_job()
		self.assertEqual(self.get_doses(self.copy), [])

	def test_one_that_was_given_and_not_recorded(self):
		"""It still stands on top, and one tap writes what really happened."""
		self.arrive()
		self.copy.db_set("first_dose_on", self.moment("08:00"))
		with at(self.moment("14:30")):
			self.run_job()
			[late] = self.nurse_does(get_pass)["late"]
			self.assertEqual((late["recorded"]["status"], late["recorded"]["by"]), (MISSED, None))
			answer = self.record(self.copy, given_on=str(self.moment("08:10")))
			self.assertEqual(
				self.record(self.copy)["recorded"]["dose"], answer["recorded"]["dose"], "A second tap"
			)
			self.assertEqual(self.nurse_does(get_pass)["late"], [])
			self.assertEqual(answer["count_left"], 4)
			self.run_job()
		self.assertEqual(self.get_doses(self.copy), [GIVEN])

	def test_one_that_really_was_missed_leaves_the_top(self):
		self.arrive()
		self.copy.db_set("first_dose_on", self.moment("08:00"))
		with at(self.moment("14:30")):
			self.run_job()
			[late] = self.nurse_does(get_pass)["late"]
			self.nurse_does(correct_dose, late["recorded"]["dose"], MISSED, None, "On the hike")
			self.assertEqual(self.nurse_does(get_pass)["late"], [])


class TestNewTimes(MedPassTestCase):
	"""They count from tomorrow, for the four meals and for the hours of a day camp."""

	def setUp(self):
		super().setUp()
		self.arrive(days=-3)
		self.copy = self.make_copy(first_dose_on=self.moment("08:00", -1), at_dinner=0, at_breakfast=1)

	def test_each_day_goes_by_its_own_time(self):
		"""Before breakfast, after it, twice on one day, and again on the next one."""
		for time in ("07:00", "10:00"):
			self.change_times(self.moment("07:30"), breakfast_time=time)
			expected = [self.moment("08:00", -1), self.moment("08:00"), self.moment(time, 1)]
			self.assertEqual(self.due_on(-1, 1), expected)
		self.change_times(self.moment("08:30", 1), breakfast_time="09:00")
		times = {-1: "08:00", 0: "08:00", 1: "10:00", 2: "09:00"}
		self.assertEqual(self.due_on(-1, 2), [self.moment(time, day) for day, time in times.items()])

		self.change_times(self.moment("08:35", 1), breakfast_time="10:00")
		self.assertEqual(self.due_on(1, 2), [self.moment("10:00", 1), self.moment("10:00", 2)])

	def test_who_had_breakfast_gets_no_second_one_today(self):
		with at(self.moment("08:05")):
			first = self.record(self.copy)
			self.change_times(self.moment("08:05"), breakfast_time="09:30")
			self.assertEqual(self.record(self.copy), first)
			[found] = self.nurse_does(get_pass)["passes"]
		self.assertEqual((found["due_on"], found["to_give"]), (self.moment("08:00"), 0))

	def test_a_job_that_comes_days_later_goes_by_the_old_times(self):
		"""Breakfast was at eight, and the medicine stopped at half past seven."""
		stopped = {"stopped_on": self.moment("07:30"), "status": "Stopped"}
		self.copy.db_set({**stopped, "first_dose_on": self.moment("08:00", -2)})
		other = self.make_copy(first_dose_on=self.moment("08:00", -2), at_dinner=0, at_breakfast=1)
		self.change_times(self.moment("22:00"), breakfast_time="07:00")
		with at(self.moment("14:00", 3)):
			self.run_job()
		rows = get_last({"medication": ("in", [self.copy.name, other.name])})
		found = {
			(row.medication, (row.dose_date - getdate(self.day(0))).days, row.due_on.hour) for row in rows
		}
		days = {-2: 8, -1: 8, 0: 8, 1: 7, 2: 7, 3: 7}
		expected = {(self.copy.name, day, 8) for day in (-2, -1)}
		self.assertEqual(found, expected | {(other.name, day, hour) for day, hour in days.items()})

	def test_a_meal_that_moves_onto_an_own_time_keeps_both_doses(self):
		"""The nurse has accepted both. The family means one dose, when they write the time of a meal twice."""
		self.copy.db_set("other_time", "10:00")
		row = make_medication(self.person, at_breakfast=1, at_dinner=0, other_time="10:00")
		self.assertEqual(list(get_pass_times(row, getdate(self.day(1)))), ["Breakfast", "10:00"])
		self.change_times(breakfast_time="10:00")
		self.assertEqual(self.due(1, 1), [(1, "Breakfast"), (1, "10:00")])
		self.assertEqual(list(get_pass_times(row, getdate(self.day(1)))), ["Breakfast"])

	def test_nobody_loses_the_old_times(self):
		"""What a browser sends counts for nothing, and another change of the settings leaves them."""
		self.change_times(breakfast_time="07:00")
		self.change_times(earlier_times=None)
		self.change_times(earlier_times="{}", lunch_time="12:30")
		self.assertEqual(self.due_on(0, 1), [self.moment("08:00"), self.moment("07:00", 1)])

	def make_day_camper(self, **hours) -> tuple[Document, Document]:
		"""(the camp week, the medicine of Omar), who comes at twenty past eight on each day and goes home at four."""
		week = self.make_running_week("Day Camp", -1, 2, session_type="Day Camp Week", **hours)
		omar = self.make_camper("Omar", week)
		for day in (-1, 0, 1):
			self.release(self.arrive(omar, "08:20", day), "16:00", day)
		first = self.moment("12:00", -1)
		return week, self.make_copy(omar, first_dose_on=first, at_dinner=0, at_lunch=1, at_breakfast=1)

	def test_new_hours_of_a_day_camp(self):
		week, copy = self.make_day_camper(start_time="08:30", end_time="16:00")
		lunches = [(day, "Lunch") for day in (-1, 0, 1)]
		self.assertEqual(self.due(-1, 1, medication=copy.name), lunches)
		week.reload().update({"start_time": "07:45"}).save()
		found = [*lunches[:2], (1, "Breakfast"), lunches[2]]
		self.assertEqual(self.due(-1, 1, medication=copy.name), found)
		week.reload().update({"start_time": "08:30", "end_time": "11:00"}).save()
		self.assertEqual(self.due(-1, 1, medication=copy.name), lunches[:2])

	def test_the_first_hours_of_a_day_camp(self):
		week, copy = self.make_day_camper()
		week.reload().update({"start_time": "07:45"}).save()
		found = [(-1, "Lunch"), (0, "Lunch"), (1, "Breakfast"), (1, "Lunch")]
		self.assertEqual(self.due(-1, 1, medication=copy.name), found)


class TestClockChange(MedPassTestCase):
	def test_no_dose_doubles_in_the_night_of_the_clock_change(self):
		"""Campit keeps the time of the clock on the wall, so between two and three it is twice the same time."""
		copy = self.make_copy(at_dinner=0, other_time="02:30")
		self.arrive(time="00:10")
		for _hour in range(2):
			with at(self.moment("02:35")):
				self.record(copy, "02:30")
				self.run_job()
		self.assertEqual(self.get_doses(copy), [GIVEN])
		[slot] = get_due(self.moment("00:00"), self.moment("23:00"))
		self.assertFalse(is_late(slot, self.moment("03:35") + timedelta(hours=1)))
