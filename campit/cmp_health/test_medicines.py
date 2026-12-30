# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The table of the nurse: what the family wrote down, the frozen copy of the camp, and what she decides about it."""

from datetime import datetime

import frappe
from frappe import client
from frappe.desk.form.utils import update_comment
from frappe.model.document import Document
from frappe.utils import add_days, get_datetime, nowdate

from campit.cmp_camp import stays
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_health.arrivals import get_arrivals
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	ACCEPTED,
	PENDING,
	REFUSED,
	RETURNED,
	STOPPED,
	get_camp_answers,
	get_medications,
)
from campit.cmp_health.med_pass import correct_dose, get_pass, record_dose
from campit.cmp_health.medicines import (
	accept,
	add_medicine,
	count_again,
	give_back,
	refuse_medicine,
	stop,
	take_over,
)
from campit.cmp_staff.duty import GATE, NURSE
from campit.cmp_staff.test_duty import DutyTestCase
from campit.tests.clock import at
from campit.tests.people import make_person, make_user

MEDICINE = {"medication_name": "Amoxicillin", "dose": "5 ml", "at_lunch": 1}
MEDICATION = "Cmp Medication"
TIMES = {"breakfast_time": "08:00", "lunch_time": "12:00", "dinner_time": "18:00", "bedtime_time": "21:00"}


class HealthTestCase(DutyTestCase):
	"""Anna came to the running camp week this morning at seven, and it is nine o'clock."""

	def setUp(self):
		# Also when the clock of a test stands on another day.
		self.today = nowdate()
		super().setUp()
		for field, value in {**TIMES, "earlier_times": None}.items():
			self.set_switch(field, value)
		self.nurse = self.users[NURSE]
		self.anna = self.make_camper()
		self.person = self.anna.attendee
		self.key = frappe.generate_hash(length=20)

	def day(self, days: int) -> str:
		return add_days(self.today, days)

	def moment(self, time: str, days: int = 0) -> datetime:
		return get_datetime(f"{self.day(days)} {time}")

	def arrive(self, registration: Document | None = None, time: str = "07:00", days: int = 0) -> Document:
		return make_check_in(registration or self.anna, arrived_on=self.moment(time, days))

	def release(self, check_in: Document, time: str, days: int = 0) -> None:
		check_in.save_by_code(status=RELEASED, collected_at=self.moment(time, days))

	def nurse_does(self, method, *args, **kwargs):
		return self.call(self.nurse, method, *args, **kwargs)

	def make_copy(
		self, registration: Document | None = None, count=None, first: str = "00:00", **values
	) -> Document:
		"""A medicine that the nurse has accepted, due since this morning."""
		registration = registration or self.anna
		values = {"first_dose_on": self.moment(first), "status": ACCEPTED, **values}
		if count is not None:
			values = {"count_received": count, "count_left": count, "count_per_dose": 1, **values}
		return make_medication(
			registration.attendee, registration=registration.name, event=registration.event, **values
		)

	def refuse(self, words: str, method, *args, **kwargs) -> dict:
		"""*method* refuses the nurse with *words*. Returns what else its answer has."""
		frappe.local.response = frappe._dict()
		with self.assertRaisesRegex(frappe.ValidationError, words):
			self.nurse_does(method, *args, **kwargs)
		frappe.clear_messages()
		return frappe.local.response


class TestAccept(HealthTestCase):
	def setUp(self):
		super().setUp()
		self.row = make_medication(self.person, at_breakfast=1)

	def accept(self, first: str | None = "18:00", count=None, per_dose=None, row=None, **values) -> str:
		row = (row or self.row).reload()
		first = first and str(self.moment(first))
		registration = values.pop("registration", self.anna.name)
		return self.nurse_does(accept, registration, row.name, first, count, per_dose, str(row.modified))

	def test_the_camp_gets_a_copy_and_the_family_keeps_its_row(self):
		self.arrive()
		with at(self.moment("09:00")):
			copy = frappe.get_doc("Cmp Medication", self.accept(count="10", per_dose=0.5))
		self.assertEqual(
			(
				copy.status,
				copy.family_medication,
				copy.registration,
				copy.event,
				copy.medication_name,
				copy.dose,
			),
			(ACCEPTED, self.row.name, self.anna.name, self.week.name, "Cetirizine", "1 tablet"),
		)
		self.assertEqual((copy.at_breakfast, copy.at_dinner, copy.accepted_by), (1, 1, self.nurse))
		self.assertEqual(
			(copy.count_received, copy.count_left, copy.count_per_dose, copy.first_dose_on),
			(10, 10, 0.5, self.moment("18:00")),
		)
		row = self.row.reload()
		self.assertEqual(
			(row.status, row.registration, row.event, row.first_dose_on), (PENDING, None, None, None)
		)
		self.assertEqual([found.name for found in get_medications(self.person)], [row.name])

	def test_a_second_tap_makes_no_second_copy_and_a_second_nurse_reads_who_was_first(self):
		with at(self.moment("09:00")):
			copy = self.accept()
			self.assertEqual(self.accept(), copy)
			other = make_user("Camp Nurse")
			with self.assertRaisesRegex(
				frappe.ValidationError, "Phoebe Testfamily changed this in the meantime"
			):
				self.nurse = other
				self.accept()
		self.assertEqual(frappe.db.count("Cmp Medication", {"registration": self.anna.name}), 1)

	def test_the_first_dose_is_asked_with_the_next_pass_that_has_not_begun(self):
		"""Most children had their morning dose at home."""
		self.arrive()
		with at(self.moment("09:00")):
			answer = self.refuse("Choose the first dose at camp", self.accept, None)
			passes = [
				(dose["pass_time"], dose["first_dose_on"], dose["is_next"]) for dose in answer.first_doses
			]
			self.assertEqual(
				passes,
				[
					("Breakfast", self.moment("08:00"), False),
					("Dinner", self.moment("18:00"), True),
					("Breakfast", self.moment("08:00", 1), False),
					("Dinner", self.moment("18:00", 1), False),
				],
			)
			self.assertEqual(answer.asks, "first_dose")
			self.refuse("Choose the first dose", self.accept, "12:00")
		self.assertFalse(frappe.db.exists("Cmp Medication", {"registration": self.anna.name}))

	def test_who_is_not_here_yet_gets_no_suggestion_from_before_the_camp_week(self):
		def suggest(**hours) -> list[datetime]:
			week = self.make_running_week("Canoe Trip", 0, 4, **hours)
			omar = self.make_camper("Omar", week)
			row = make_medication(omar.attendee, **MEDICINE, at_breakfast=1)
			answer = self.refuse("Choose the first dose", self.accept, None, row=row, registration=omar.name)
			return [dose["first_dose_on"] for dose in answer.first_doses if dose["is_next"]]

		with at(self.moment("07:00")):
			self.assertEqual(suggest(start_time="16:00"), [self.moment("18:00")])
			self.assertEqual(suggest(start_time="10:00"), [self.moment("12:00")])
			self.assertEqual(suggest(), [], "Nobody knows when they come")

	def test_words_that_the_family_changed_meanwhile_are_not_accepted(self):
		seen = str(self.row.reload().modified)
		self.row.update({"dose": "2 tablets"}).save()
		with at(self.moment("09:00")):
			for method, *values in (
				(accept, str(self.moment("18:00")), None, None),
				(refuse_medicine, "No label"),
			):
				self.refuse("look at it again", method, self.anna.name, self.row.name, *values, seen)

	def test_the_time_of_a_chosen_meal_is_no_time_of_its_own(self):
		"""Or a new time of breakfast in the settings would make two doses out of one."""
		row = make_medication(self.person, at_breakfast=1, other_time="08:00")
		with at(self.moment("09:00")):
			copy = frappe.get_doc(MEDICATION, self.accept(row=row))
			other = make_medication(self.person, at_breakfast=1, other_time="10:00")
			other = frappe.get_doc(MEDICATION, self.accept(row=other))
		self.assertEqual((copy.at_breakfast, copy.other_time), (1, None))
		self.assertEqual(other.get_formatted("other_time"), "10:00:00")

	def test_who_is_here_on_the_evening_before_gets_a_dose_on_that_evening(self):
		week = self.make_running_week("Later Week", 1, 5)
		omar = self.make_camper("Omar", week)
		row = make_medication(omar.attendee)
		with at(self.moment("16:00")):
			self.refuse("Choose the first dose", self.accept, row=row, registration=omar.name)
			self.arrive(omar, "15:00")
			self.accept(row=row, registration=omar.name)

	def test_a_medicine_without_a_pass_needs_no_first_dose(self):
		for values in ({"is_prn": 1, "prn_instructions": "Hives"}, {"at_dinner": 1, "self_carry": 1}):
			row = make_medication(self.person, **{"at_dinner": 0, **values})
			copy = frappe.get_doc("Cmp Medication", self.accept(None, row=row))
			self.assertIsNone(copy.first_dose_on)

	def test_nobody_changes_what_the_camp_noted(self):
		copy = self.make_copy(count=5)
		self.nurse_does(count_again, copy.name, 3, "One fell down")
		comment = frappe.get_last_doc("Comment", {"reference_name": copy.name})
		with self.assertRaisesRegex(frappe.PermissionError, "stays as it was written"):
			self.nurse_does(update_comment, comment.name, "Counted 5")
		comment = copy.add_comment("Comment", "Asked the mother")
		self.assertRaises(frappe.PermissionError, update_comment, comment.name, "Asked nobody")

	def test_a_count_must_be_a_number_and_an_empty_one_is_not_counted(self):
		with at(self.moment("09:00")):
			for count, per_dose in (("many", 1), (-1, 1), (10, 0), (10, "x")):
				with self.subTest(count=count, per_dose=per_dose):
					self.refuse("Type how many", self.accept, "18:00", count, per_dose)
			copy = frappe.get_doc("Cmp Medication", self.accept())
			self.assertEqual((copy.count_received, copy.count_left, copy.count_per_dose), (0, 0, 0))
			self.nurse_does(stop, copy.name, "New label")
			copy = frappe.get_doc("Cmp Medication", self.accept(count="7,5"))
			self.assertEqual((copy.count_left, copy.count_per_dose), (7.5, 1))

	def test_a_refusal_needs_a_reason_and_can_be_taken_back(self):
		seen = str(self.row.reload().modified)
		self.refuse("Write down why", refuse_medicine, self.anna.name, self.row.name, " ", seen)
		name = self.nurse_does(refuse_medicine, self.anna.name, self.row.name, "No label", seen)
		copy = frappe.get_doc("Cmp Medication", name)
		self.assertEqual((copy.status, copy.refusal_reason, copy.accepted_by), (REFUSED, "No label", None))
		self.assertEqual(
			self.nurse_does(refuse_medicine, self.anna.name, self.row.name, "No label", seen), name
		)
		with at(self.moment("09:00")):
			self.assertNotEqual(self.accept(), name)
			self.refuse("Accepted", refuse_medicine, self.anna.name, self.row.name, "No", seen)

	def test_only_the_medicines_of_a_camper_of_this_week(self):
		other = make_medication(make_person("Omar", 10).name)
		with at(self.moment("09:00")):
			self.refuse("look at it again", self.accept, row=other)
			last = self.make_camper("Ben", self.make_running_week("Last Summer", -300, -295))
			for registration in (last.name, "CREG-404"):
				with self.assertRaisesRegex(frappe.PermissionError, "We can't find this camper"):
					self.accept(registration=registration)
			self.anna.db_set("status", "Waitlisted")
			with self.assertRaisesRegex(frappe.PermissionError, "We can't find this camper"):
				self.accept()

	def test_at_a_day_camp_only_its_hours_count(self):
		week = self.make_running_week(
			"Day Camp", 0, 4, session_type="Day Camp Week", start_time="09:00", end_time="16:00"
		)
		omar = self.make_camper("Omar", week)
		at_home, at_camp = make_medication(omar.attendee), make_medication(omar.attendee, **MEDICINE)
		with at(self.moment("09:05")):
			self.refuse("at home at the times", self.accept, row=at_home, registration=omar.name)
			self.accept("12:00", row=at_camp, registration=omar.name)


class TestAddAMedicine(HealthTestCase):
	def add(self, key: str | None = None, first: str = "12:00", confirmed: bool = False, **values) -> str:
		values = {**MEDICINE, **values}
		with at(self.moment("09:00")):
			return self.nurse_does(
				add_medicine,
				self.anna.name,
				values,
				key or self.key,
				str(self.moment(first)),
				5,
				1,
				confirmed=confirmed,
			)

	def test_what_is_in_the_bag_is_accepted_in_one_step_and_the_family_gets_the_row(self):
		profile = make_profile(self.person, takes_medications="No")
		copy = frappe.get_doc("Cmp Medication", self.add())
		self.assertEqual(self.add(), copy.name, "A second tap")
		row = frappe.get_doc("Cmp Medication", copy.family_medication)
		self.assertEqual(
			(copy.status, copy.count_left, row.status, row.registration), (ACCEPTED, 5, PENDING, None)
		)
		self.assertEqual(frappe.db.count("Cmp Medication", {"person": self.person}), 2)
		self.assertEqual(profile.reload().takes_medications, "Yes")

	def test_the_same_medicine_is_asked_once(self):
		make_medication(self.person, medication_name="amoxicillin ")
		with at(self.moment("09:00")):
			answer = self.refuse("has this medicine already", self.add)
		self.assertEqual(answer.asks, "same")
		self.add(confirmed=True)
		answer = self.refuse("has this medicine already", self.add, self.key[::-1])
		self.assertEqual(answer.asks, "same")

	def test_a_change_is_a_stop_and_a_new_one_and_the_next_week_has_it_once(self):
		copy = frappe.get_doc("Cmp Medication", self.add())
		self.nurse_does(stop, copy.name, "The doctor changed the dose")
		new = frappe.get_doc("Cmp Medication", self.add(self.key[::-1], dose="10 ml"))
		self.assertEqual((new.family_medication, new.dose), (copy.family_medication, "10 ml"))
		self.assertEqual(copy.reload().dose, "5 ml")
		[row] = get_medications(self.person, ["name", "dose"])
		self.assertEqual(row.dose, "10 ml")

	def test_the_first_dose_is_asked_and_nothing_is_stored_before(self):
		with at(self.moment("09:00")):
			answer = self.refuse("Choose the first dose", add_medicine, self.anna.name, MEDICINE, self.key)
		self.assertEqual(answer.first_doses[0]["first_dose_on"], self.moment("12:00"))

	def test_only_what_a_family_can_type(self):
		for field in ("status", "registration", "count_left"):
			self.refuse("The camp does not ask this", self.add, **{field: "x"})


class TestFrozenCopy(HealthTestCase):
	def setUp(self):
		super().setUp()
		self.copy = self.make_copy(count=5)

	def test_nobody_changes_or_makes_one_by_hand(self):
		new = {"doctype": "Cmp Medication", "person": self.person, **MEDICINE, "registration": self.anna.name}
		for user in (self.nurse, "Administrator"):
			with self.subTest(user):
				for method, *args in (
					(client.set_value, "Cmp Medication", self.copy.name, "dose", "9 tablets"),
					(client.set_value, "Cmp Medication", self.copy.name, "registration", None),
					(client.save, {**self.copy.reload().as_dict(), "count_left": 99}),
					(client.insert, new),
				):
					with self.assertRaisesRegex(frappe.ValidationError, "stays as it is"):
						self.call(user, method, *args)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Cmp Medication", self.copy.name)
		self.assertEqual((self.copy.reload().dose, self.copy.count_left), ("1 tablet", 5))

	def test_a_row_of_the_family_gets_nothing_of_the_camp(self):
		row = {
			"doctype": "Cmp Medication",
			"person": self.person,
			**MEDICINE,
			"status": ACCEPTED,
			"count_left": 9,
		}
		row = self.nurse_does(client.insert, row)
		self.assertEqual((row.status, row.count_left or 0), (PENDING, 0))


class TestWhatTheFamilyReads(HealthTestCase):
	def test_the_answer_of_a_camp_week_that_is_not_over(self):
		row = make_medication(self.person)
		self.assertEqual(get_camp_answers(self.person), {})
		copy = self.make_copy(family_medication=row.name)
		self.assertEqual(
			get_camp_answers(self.person)[row.name], {"status": ACCEPTED, "title": "Junior Week"}
		)
		self.nurse_does(stop, copy.name, "Rash")
		self.assertEqual(get_camp_answers(self.person)[row.name].status, STOPPED)
		self.assertNotIn("Rash", frappe.as_json(get_camp_answers(self.person)))

		later = self.make_running_week("Canoe Trip", 6, 9)
		later = make_registration(later, frappe.get_doc("Cmp Person", self.person), override_reason="Yes")
		copy = self.make_copy(later, family_medication=row.name)
		self.make_copy(family_medication=row.name, status=REFUSED)
		self.assertEqual(get_camp_answers(self.person)[row.name].status, ACCEPTED, "One week has it")
		with at(self.moment("09:00", 10)):
			self.assertEqual(get_camp_answers(self.person), {}, "Nobody gave it back last summer")


class TestStopCountAndReturn(HealthTestCase):
	def test_stop_needs_a_reason_and_happens_once(self):
		copy = self.make_copy(count=5)
		self.refuse("Write down why", stop, copy.name, "")
		self.nurse_does(stop, copy.name, "Rash")
		self.nurse_does(stop, copy.name, "Rash")
		copy.reload()
		self.assertEqual((copy.status, copy.stopped_by, copy.stop_reason), (STOPPED, self.nurse, "Rash"))
		self.nurse = make_user("Camp Nurse")
		self.refuse("Phoebe Testfamily changed this in the meantime: Stopped", stop, copy.name, "Rash")

	def test_a_new_count_needs_a_reason_only_when_it_differs(self):
		copy = self.make_copy(count=5)
		self.assertEqual(self.nurse_does(count_again, copy.name, 5), 5)
		self.assertEqual(self.refuse("another number", count_again, copy.name, 4.5).asks, "reason")
		self.assertEqual(self.nurse_does(count_again, copy.name, 4.5, "One broke"), 4.5)
		comment = frappe.get_last_doc("Comment", {"reference_name": copy.name})
		self.assertEqual(comment.content, "Counted 4.5, and 5 were expected. One broke")
		self.assertEqual((copy.reload().count_left, copy.count_received), (4.5, 5))

	def test_what_nobody_counted_can_be_counted_later(self):
		copy = self.make_copy()
		self.assertEqual(self.nurse_does(count_again, copy.name, 8, None, 0.5), 8)
		self.assertEqual((copy.reload().count_received, copy.count_per_dose), (8, 0.5))

	def test_it_goes_home_with_its_count(self):
		copies = [self.make_copy(count=5) for _number in range(3)]
		self.nurse_does(give_back, copies[0].name)
		self.nurse_does(give_back, copies[0].name, 3)
		self.nurse_does(give_back, copies[1].name, 4)
		self.nurse_does(give_back, copies[2].name, None, "Lost on the hike")
		found = [(copy.reload().status, copy.count_returned) for copy in copies]
		self.assertEqual(found, [(RETURNED, 5), (RETURNED, 4), (RETURNED, 0)])
		comment = frappe.get_last_doc("Comment", {"reference_name": copies[2].name})
		self.assertEqual(comment.content, "Not returned: Lost on the hike")
		self.refuse("Returned", stop, copies[0].name, "Rash")

	def test_after_the_camp_week_it_can_go_home_and_nothing_else_goes_on(self):
		copy = self.make_copy(count=5)
		with at(self.moment("09:00", 6)):
			for method, *args in ((stop, "Rash"), (count_again, 5)):
				self.assert_refused(
					self.nurse,
					"This is not open to you right now. Please ask the camp office.",
					method,
					copy.name,
					*args,
				)
			self.nurse_does(give_back, copy.name)
		self.assertEqual(copy.reload().status, RETURNED)


class TestArrivals(HealthTestCase):
	def find(self, registration: Document | None = None) -> dict:
		cards = self.nurse_does(get_arrivals)["cards"]
		return next(card for card in cards if card["registration"] == (registration or self.anna).name)

	def test_who_is_here_comes_before_who_is_expected(self):
		week = self.make_running_week("Canoe Trip", 0, 4)
		omar = self.make_camper("Omar", week)
		make_medication(omar.attendee)
		self.arrive()
		with at(self.moment("09:00")):
			answer = self.nurse_does(get_arrivals)
		cards = [(card["registration"], card["is_here"], len(card["to_accept"])) for card in answer["cards"]]
		self.assertEqual(cards, [(self.anna.name, True, 0), (omar.name, False, 1)])
		self.assertEqual(answer["people"][omar.attendee]["name"], "Omar Testfamily")

	def test_a_medicine_is_there_once_until_it_has_an_answer(self):
		row, other = make_medication(self.person), make_medication(self.person, **MEDICINE)
		self.arrive()
		with at(self.moment("09:00")):
			card = self.find()
			self.assertEqual([found["medication"] for found in card["to_accept"]], [row.name, other.name])
			self.nurse_does(
				accept,
				self.anna.name,
				row.name,
				str(self.moment("18:00")),
				5,
				1,
				card["to_accept"][0]["modified"],
			)
			self.nurse_does(
				refuse_medicine, self.anna.name, other.name, "No label", card["to_accept"][1]["modified"]
			)
			card = self.find()
		self.assertEqual(card["to_accept"], [])
		found = [(copy["status"], copy["count_left"], copy["why"]) for copy in card["decided"]]
		self.assertEqual(found, [(ACCEPTED, 5, None), (REFUSED, None, "No label")])
		self.assertEqual(card["decided"][1]["row"]["medication"], other.name, "To accept it after all")

	def test_a_second_answer_takes_the_place_of_a_refusal_and_follows_a_stop(self):
		row = make_medication(self.person)
		self.arrive()
		seen, first = str(row.modified), str(self.moment("18:00"))
		take = (accept, self.anna.name, row.name, first, None, None, seen)
		with at(self.moment("09:00")):
			self.nurse_does(refuse_medicine, self.anna.name, row.name, "No label", seen)
			copy = self.nurse_does(*take)
			[answer] = self.find()["decided"]
			self.assertEqual((answer["status"], answer["row"]), (ACCEPTED, None))
			self.assertEqual(answer["first_dose_on"], self.moment("18:00"), "It is not in Med Pass yet")

			self.nurse_does(stop, copy, "Rash")
			[answer] = self.find()["decided"]
			self.assertEqual((answer["status"], answer["row"]["medication"]), (STOPPED, row.name))
			self.nurse_does(*take)
			found = [(answer["status"], answer["row"]) for answer in self.find()["decided"]]
			self.assertEqual(found, [(STOPPED, None), (ACCEPTED, None)], "The camp still has the first one")
			copy = frappe.db.get_value(
				MEDICATION, {"registration": self.anna.name, "status": ACCEPTED}, "name"
			)
			self.nurse_does(give_back, copy)
			answer = self.find()["decided"][-1]
			self.assertEqual((answer["status"], answer["row"]["medication"]), (RETURNED, row.name))
		with at(self.moment("18:00")):
			self.assertEqual([answer["first_dose_on"] for answer in self.find()["decided"]], [None, None])

	def test_the_bag_of_somebody_who_went_home_stays_in_the_list(self):
		check_in = self.arrive()
		self.make_copy(count=3)
		self.release(check_in, "08:00")
		card = self.find()
		self.assertEqual((card["has_left"], card["is_here"], len(card["decided"])), (True, False, 1))


class TestTakeOver(HealthTestCase):
	"""Anna stays from one camp week into the next one, which begins today."""

	def setUp(self):
		super().setUp()
		self.anna = self.make_camper(week=self.make_running_week("Hiking Week", -6, 0))
		self.person = self.anna.attendee
		self.next_week = self.make_running_week("Canoe Trip", 0, 5)
		self.next = make_registration(
			self.next_week, frappe.get_doc("Cmp Person", self.person), override_reason="Yes"
		)

	def make_older(self, count: float = 10, **words) -> tuple[Document, Document]:
		"""(the medicine of the family, what the camp has of it since the camp week before)."""
		row = make_medication(self.person, **words)
		return row, self.make_copy(count=count, family_medication=row.name, **words)

	def get_card(self) -> dict:
		cards = self.nurse_does(get_arrivals)["cards"]
		return next(card for card in cards if card["registration"] == self.next.name)

	def stay(self, time: str = "13:00") -> None:
		self.release(self.arrive(days=-2), time)
		self.arrive(self.next, time)

	def test_everything_goes_on_in_one_tap_with_the_count_that_is_left(self):
		row, copy = self.make_older(at_lunch=1)
		copy.db_set("count_left", 6.5)
		self.make_copy(status=STOPPED)
		self.stay()
		with at(self.moment("13:05")):
			card = next(iter(self.nurse_does(get_arrivals)["cards"]))
			self.assertEqual(card["registration"], self.next.name)
			self.assertEqual(card["to_take_over"], [{"medication_name": "Cetirizine", "dose": "1 tablet"}])
			[new] = self.nurse_does(take_over, self.next.name)
			self.assertEqual(self.nurse_does(take_over, self.next.name), [])
		new, old = frappe.get_doc("Cmp Medication", new), copy.reload()
		self.assertEqual((old.status, old.count_returned), (RETURNED, 6.5))
		self.assertEqual(
			(new.status, new.count_received, new.count_left, new.first_dose_on, new.family_medication),
			(ACCEPTED, 6.5, 6.5, self.moment("18:00"), row.name),
		)

	def test_a_new_time_of_a_meal_is_no_change_of_the_family(self):
		"""They wrote breakfast and eight o'clock, and the camp took it as one dose."""
		row = make_medication(self.person, at_breakfast=1, other_time="08:00")
		self.release(self.arrive(days=-2), "13:00")
		seen, first = str(row.modified), str(self.moment("18:00", -1))
		with at(self.moment("09:00", -1)):
			self.nurse_does(accept, self.anna.name, row.name, first, None, None, seen)
			frappe.get_doc("Cmp Settings").update({"breakfast_time": "07:30"}).save()
		self.arrive(self.next, "13:00")
		with at(self.moment("13:05")):
			card = self.get_card()
			self.assertEqual((len(card["to_take_over"]), card["changed"]), (1, []))
			self.assertEqual(len(self.nurse_does(take_over, self.next.name)), 1)

	def test_who_goes_back_to_the_week_before_waits_for_the_nurse(self):
		"""She took the medicine over, and then the gate undid the arrival of the next camp week."""
		self.make_older(at_lunch=1)
		self.arrive(days=-2)
		with at(self.moment("13:05")):
			stay = self.call(self.users[GATE], stays.begin, self.next)
			self.nurse_does(take_over, self.next.name)
			self.assertEqual(self.nurse_does(get_pass)["not_accepted"], 0)
			[stay] = stays.get_stays({"name": stay.name})
			self.call(self.users[GATE], stays.undo, stay, "Not yet", False)
			answer = self.nurse_does(get_pass)
			card = next(
				card
				for card in self.nurse_does(get_arrivals)["cards"]
				if card["registration"] == self.anna.name
			)
		self.assertEqual((answer["not_accepted"], card["has_to_accept"]), (1, True))
		self.assertEqual(card["decided"][0]["status"], RETURNED, "With the button Accept Again")

	def test_what_the_family_changed_or_removed_at_home_is_not_taken_over(self):
		self.make_older(medication_name="Cetirizine")
		changed, _copy = self.make_older(medication_name="Ritalin", dose="10 mg")
		removed, _copy = self.make_older(medication_name="Ibuprofen", dose="200 mg")
		self.stay()
		changed.update({"dose": "5 mg"}).save()
		# As campit.health_form.remove_medication does it.
		frappe.db.set_value(MEDICATION, {"family_medication": removed.name}, "family_medication", None)
		removed.delete()
		with at(self.moment("13:05")):
			card = self.get_card()
			self.assertEqual([one["medication_name"] for one in card["to_take_over"]], ["Cetirizine"])
			self.assertEqual(
				card["changed"],
				[
					{"medication_name": "Ritalin", "dose": "10 mg"},
					{"medication_name": "Ibuprofen", "dose": "200 mg"},
				],
			)
			self.assertEqual([row["dose"] for row in card["to_accept"]], ["1 tablet", "5 mg"])
			[new] = self.nurse_does(take_over, self.next.name)
		self.assertEqual(frappe.db.get_value(MEDICATION, new, "medication_name"), "Cetirizine")

	def test_a_dose_of_the_evening_before_takes_a_tablet_from_the_new_one(self):
		_row, old = self.make_older(3, at_breakfast=1)
		self.stay("07:30")
		with at(self.moment("07:35")):
			[new] = self.nurse_does(take_over, self.next.name)
		with at(self.moment("07:40")):
			given = str(self.moment("18:05", -1))
			answer = self.nurse_does(record_dose, old.name, self.day(-1), "Dinner", given_on=given)
			self.assertEqual(answer["count_left"], 2)
			dose = answer["recorded"]["dose"]
			answer = self.nurse_does(correct_dose, dose, "Missed", None, "It was her sister")
			self.assertEqual(answer["count_left"], 3)
		self.assertEqual((old.reload().count_left, old.count_returned), (3, 3))
		self.assertEqual(frappe.db.get_value(MEDICATION, new, "count_left"), 3)

	def test_before_the_camper_is_here_it_asks_for_the_first_dose(self):
		_row, first = self.make_older(at_breakfast=1)
		_row, second = self.make_older(medication_name="Ibuprofen", at_dinner=0, other_time="15:30")
		self.release(self.arrive(days=-2), "10:00", -1)
		with at(self.moment("07:30")):
			answer = self.refuse("Choose the first dose at camp", take_over, self.next.name)
			self.assertEqual(answer.asks, "first_dose")
			self.assertEqual(
				[(dose["first_dose_on"], dose["is_next"]) for dose in answer.first_doses][:3],
				[
					(self.moment("08:00"), False),
					(self.moment("15:30"), False),
					(self.moment("18:00"), False),
				],
				"Nobody knows when the camp week begins",
			)
			self.next_week.reload().update({"start_time": "15:00"}).save()
			answer = self.refuse("Choose the first dose at camp", take_over, self.next.name)
			[suggested] = [dose["first_dose_on"] for dose in answer.first_doses if dose["is_next"]]
			self.assertEqual(suggested, self.moment("15:30"))
			self.assertEqual({first.reload().status, second.reload().status}, {ACCEPTED})
			new = self.nurse_does(take_over, self.next.name, str(self.moment("15:30")))
			self.assertEqual(self.nurse_does(take_over, self.next.name), [], "The second tap")
		rows = frappe.get_all(MEDICATION, {"name": ("in", new)}, ["medication_name", "first_dose_on"])
		self.assertEqual(
			{row.medication_name: row.first_dose_on for row in rows},
			{"Cetirizine": self.moment("18:00"), "Ibuprofen": self.moment("15:30")},
		)

	def test_a_bag_of_last_summer_is_not_taken_over(self):
		self.make_older()
		self.release(self.arrive(days=-9), "10:00", -8)
		self.arrive(self.next)
		self.assertEqual((self.get_card()["to_take_over"], self.get_card()["changed"]), ([], []))
		self.assertEqual(self.nurse_does(take_over, self.next.name), [])

	def test_a_day_camper_comes_back_on_monday(self):
		self.make_older()
		self.release(self.arrive(days=-4), "16:00", -3)
		self.arrive(self.next, "09:00")
		with at(self.moment("09:10")):
			[new] = self.nurse_does(take_over, self.next.name)
		self.assertEqual(frappe.db.get_value("Cmp Medication", new, "first_dose_on"), self.moment("18:00"))


class TestWhoDecides(HealthTestCase):
	def test_only_the_nurse_while_the_health_center_is_on(self):
		self.arrive()
		row = make_medication(self.person)
		copy = self.make_copy(count=5)
		first = str(self.moment("18:00"))
		seen = str(row.modified)
		methods = {
			"get_arrivals": (get_arrivals,),
			"accept": (accept, self.anna.name, row.name, first, None, None, seen),
			"refuse": (refuse_medicine, self.anna.name, row.name, "No label", seen),
			"add": (add_medicine, self.anna.name, MEDICINE, self.key, str(self.moment("12:00"))),
			"take over": (take_over, self.anna.name),
			"stop": (stop, copy.name, "Rash"),
			"count": (count_again, copy.name, 5),
			"give back": (give_back, copy.name),
		}
		with at(self.moment("09:00")):
			for name, (method, *args) in methods.items():
				with self.subTest(name):
					frappe.db.savepoint("campit_test")
					self.assert_only(NURSE, method, *args)
					frappe.db.rollback(save_point="campit_test")
					self.set_switch("enable_health_center", 0)
					self.assert_refused(
						self.nurse,
						"This is not open to you right now. Please ask the camp office.",
						method,
						*args,
					)
					self.set_switch("enable_health_center", 1)
