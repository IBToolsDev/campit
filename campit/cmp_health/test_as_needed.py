# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A medicine outside the Med Pass: the permission of the parents, and what the nurse sees of the last 24 hours."""

import frappe
from frappe.model.document import Document
from frappe.utils import add_years, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.as_needed import get_as_needed, get_camper, record_as_needed
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import GIVEN, MISSED
from campit.cmp_health.med_pass import correct_dose, record_dose
from campit.cmp_health.medicines import stop
from campit.cmp_health.test_medicines import HealthTestCase
from campit.cmp_staff.duty import NURSE
from campit.tests.clock import at
from campit.tests.people import make_household, make_person

DOSE = "Cmp Medication Dose"


class AsNeededTestCase(HealthTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete("Cmp Standing Order")
		self.profile = make_profile(self.person, otc_permission="Yes", food_allergies="Peanuts")
		self.order = self.make_order()
		self.arrive()

	def make_order(self, **values) -> Document:
		order = {"doctype": "Cmp Standing Order", "medication_name": "Ibuprofen", "dose": "200 mg", **values}
		return frappe.get_doc(order).insert()

	def make_own(self, **values) -> Document:
		values = {
			"medication_name": "Albuterol",
			"at_dinner": 0,
			"is_prn": 1,
			"prn_instructions": "Wheezing",
			**values,
		}
		return self.make_copy(first_dose_on=None, **values)

	def give(self, order: Document | None = None, person: str | None = None, **values) -> dict:
		if "medication" not in values:
			values["standing_order"] = (order or self.order).name
		values = {"reason": "Headache", "dose_key": frappe.generate_hash(length=20), **values}
		return self.nurse_does(record_as_needed, person or self.person, **values)

	def look(self, person: str | None = None) -> dict:
		return self.nurse_does(get_camper, person or self.person)


class TestStandingOrders(AsNeededTestCase):
	def test_the_parents_decide_for_a_child(self):
		self.give()
		for answer in ("No", None):
			self.profile.db_set("otc_permission", answer)
			with self.subTest(answer):
				self.assertEqual(self.look()["permission"], answer)
				self.refuse("have not allowed this", self.give)
				self.refuse("have not allowed this", self.give, parent_called=True, notes="She said yes")
		self.assertEqual(frappe.db.count(DOSE, {"person": self.person}), 1)

	def test_no_health_form_is_no_answer(self):
		ben = self.make_camper("Ben")
		self.arrive(ben)
		self.assertIsNone(self.look(ben.attendee)["permission"])
		self.refuse("have not allowed this", self.give, person=ben.attendee)

	def test_call_me_first(self):
		self.profile.db_set("otc_permission", "Call Me First")
		self.refuse("Call a parent first", self.give)
		self.refuse("Call a parent first", self.give, parent_called=True, notes=" ")
		self.refuse("Call a parent first", self.give, notes="She said yes")
		answer = self.give(parent_called=True, notes="Her mother said yes")
		dose = frappe.get_doc(DOSE, answer["recorded"]["dose"])
		self.assertEqual((dose.parent_called, dose.notes), (1, "Her mother said yes"))

	def test_an_adult_answers_for_themselves(self):
		counselor = make_person("Omar", 30)
		self.arrive(make_registration(self.week, counselor, selection="Counselor"))
		self.assertEqual(self.look(counselor.name)["permission"], "Adult")
		self.give(person=counselor.name)
		# The office gave a child the part of an adult.
		counselor.reload().update({"birth_date": add_years(nowdate(), -9)}).save()
		counselor.db_set("life_stage", "Adult")
		self.assertIsNone(self.look(counselor.name)["permission"])

	def test_only_an_order_that_is_active(self):
		self.order.db_set("is_active", 0)
		self.assertEqual(self.look()["orders"], [])
		self.refuse("from the standing orders", self.give)
		self.refuse("from the standing orders", self.give, standing_order=None)

	def test_more_than_the_doctor_allows_in_24_hours_needs_a_reason(self):
		"""Over midnight too, and an own medicine with the same name counts."""
		order = self.make_order(medication_name="Acetaminophen", max_doses_per_day=2)
		own = self.make_own(medication_name="acetaminophen")
		with at(self.moment("20:00")):
			self.give(order)
		with at(self.moment("23:50")):
			self.give(medication=own.name)
			self.give(self.make_order(medication_name="Other"))
		with at(self.moment("00:10", 1)):
			answer = self.refuse("last 24 hours: 2. The camp doctor allows 2", self.give, order)
			self.assertEqual(answer.asks, "most")
			answer = self.give(order, why_more="The doctor said so on the phone", notes="Fever")
		notes = frappe.db.get_value(DOSE, answer["recorded"]["dose"], "notes")
		self.assertEqual(notes, "Fever\nMore than 2 doses in 24 hours: The doctor said so on the phone")
		with at(self.moment("20:01", 1)):
			self.refuse("last 24 hours: 2", self.give, order)
		with at(self.moment("23:55", 1)):
			self.give(order)

	def test_a_dose_that_was_corrected_away_does_not_count(self):
		order = self.make_order(medication_name="Acetaminophen", max_doses_per_day=1)
		dose = self.give(order)["recorded"]["dose"]
		self.nurse_does(correct_dose, dose, MISSED, None, "The other child")
		self.give(order)


class TestOwnMedicines(AsNeededTestCase):
	def test_a_dose_that_was_corrected_away_can_be_corrected_again(self):
		dose = self.give(standing_order=self.make_order().name)["recorded"]["dose"]
		self.nurse_does(correct_dose, dose, "Missed", None, "It was her sister")
		[row] = self.nurse_does(get_camper, self.person)["given"]
		self.assertEqual((row["status"], row["given_on"], row["why"]), ("Missed", None, "It was her sister"))

		# The row that says Missed has no time any more, and now would seem too early for the next dose.
		again = (correct_dose, row["dose"], GIVEN)
		answer = self.refuse("When did the camper get it", *again, None, "It was right")
		self.assertEqual(answer.asks, "given_on")
		self.nurse_does(*again, str(self.moment("00:00")), "It was right")
		[row] = self.nurse_does(get_camper, self.person)["given"]
		self.assertEqual((row["status"], row["given_on"]), (GIVEN, self.moment("00:00")))

	def test_as_needed_with_its_count(self):
		copy = self.make_own(count=1)
		self.assertEqual(self.give(medication=copy.name)["count_left"], 0)
		self.assertEqual(self.refuse("Not enough is left", self.give, medication=copy.name).asks, "count")
		self.assertEqual(frappe.db.count(DOSE, {"medication": copy.name}), 1)
		self.assertEqual(self.give(medication=copy.name, new_count=3)["count_left"], 2)

	def test_only_the_own_ones_and_no_stopped_one(self):
		ben = self.make_camper("Ben")
		copy = self.make_own()
		self.refuse("a medicine of this camper", self.give, medication=copy.name, person=ben.attendee)
		self.refuse("a medicine of this camper", self.give, medication=self.make_copy().name)
		self.nurse_does(stop, copy.name, "Rash")
		self.refuse("a medicine of this camper", self.give, medication=copy.name)

	def test_a_second_tap_gives_one_dose(self):
		copy, key = self.make_own(count=5), frappe.generate_hash(length=20)
		for _tap in range(2):
			answer = self.give(medication=copy.name, dose_key=key)
			self.assertEqual(answer["count_left"], 4)
		self.nurse_does(correct_dose, answer["recorded"]["dose"], MISSED, None, "The other child")
		self.give(medication=copy.name, dose_key=key)
		self.assertEqual(copy.reload().count_left, 5)
		self.refuse("load the page again", self.give, medication=copy.name, dose_key="1")

	def test_the_reason_and_the_time(self):
		self.refuse("Write down why", self.give, reason=" ")
		with at(self.moment("11:00")):
			self.refuse("in the future", self.give, given_on=str(self.moment("11:30")))
			self.refuse("too long ago", self.give, given_on=str(self.moment("10:30", -1)))
			answer = self.give(given_on=str(self.moment("23:30", -1)), dose_given="1 tablet of 200 mg")
		dose = frappe.get_doc(DOSE, answer["recorded"]["dose"])
		self.assertEqual((str(dose.dose_date), dose.dose_given), (self.day(-1), "1 tablet of 200 mg"))


class TestWhatTheNurseSees(AsNeededTestCase):
	def test_every_dose_of_24_hours_whatever_it_is_called(self):
		copy = self.make_copy(at_breakfast=1)
		with at(self.moment("08:05")):
			self.nurse_does(record_dose, copy.name, self.day(0), "Breakfast")
		with at(self.moment("20:00")):
			self.give()
			given = self.look()["given"]
			self.assertEqual(
				[(dose["medication_name"], dose["given_on"], dose["amount"], dose["why"]) for dose in given],
				[
					("Ibuprofen", self.moment("20:00"), "200 mg", "Headache"),
					("Cetirizine", self.moment("08:05"), "1 tablet", None),
				],
			)
		with at(self.moment("08:06", 1)):
			self.assertEqual([dose["medication_name"] for dose in self.look()["given"]], ["Ibuprofen"])

	def test_allergies_and_whom_to_call(self):
		"""Nobody whom a pickup restriction keeps from the child, also when the health form names them."""
		mother, father = (
			make_person("Mary", 40, primary_phone="+1 555 010 0001"),
			make_person("Joe", 41, primary_phone="+1 555 010 0002"),
		)
		make_household("Testfamily", {mother.name: "Adult", father.name: "Adult", self.person: "Child"})
		self.profile.update(
			{
				"emergency_contact_name": "Joe Testfamily",
				"emergency_contact_phone": "+1 555 010 0002",
				"emergency_contact_2_name": "Aunt Carol",
				"emergency_contact_2_phone": "+1 555 010 0003",
			}
		).save()
		names = [row["name"] for row in self.look()["phones"]]
		self.assertEqual(names, ["Mary Testfamily", "Joe Testfamily", "Aunt Carol"])
		restrict(self.person, father.name)
		found = self.look()
		self.assertEqual([row["name"] for row in found["phones"]], ["Mary Testfamily", "Aunt Carol"])
		self.assertEqual(found["food_allergies"], "Peanuts")

	def test_the_list_has_everyone_here_and_those_with_an_own_medicine_first(self):
		ben = self.make_camper("Aaron")
		self.arrive(ben)
		self.make_own()
		self.make_own(medication_name="EpiPen", is_prn=0, self_carry=1, at_lunch=1)
		campers = self.nurse_does(get_as_needed)["campers"]
		self.assertEqual([camper["person"] for camper in campers], [self.person, ben.attendee])
		self.assertEqual([row["medication_name"] for row in campers[0]["medicines"]], ["Albuterol", "EpiPen"])

	def test_only_the_nurse_and_only_the_campers_of_this_week(self):
		self.assert_only(NURSE, get_as_needed)
		self.assert_only(NURSE, get_camper, self.person)
		self.assert_only(
			NURSE, record_as_needed, self.person, "Headache", self.key, standing_order=self.order.name
		)
		omar = make_person("Omar", 9).name
		for method, *args in ((get_camper,), (record_as_needed, "Headache", self.key)):
			with self.assertRaisesRegex(frappe.PermissionError, "We can't find this camper"):
				self.nurse_does(method, omar, *args)
		self.set_switch("enable_health_center", 0)
		words = "This is not open to you right now. Please ask the camp office."
		self.assert_refused(self.nurse, words, get_as_needed)
		self.assert_refused(self.nurse, words, get_camper, self.person)
		self.assert_refused(
			self.nurse,
			words,
			record_as_needed,
			self.person,
			"Headache",
			self.key,
			standing_order=self.order.name,
		)
