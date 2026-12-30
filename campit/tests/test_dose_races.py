# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Two nurses with one camper at the same moment, each with their own connection to the database.

These tests store real records and delete them at the end.
"""

from functools import partial

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, get_datetime, nowdate

from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_health.as_needed import record_as_needed
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import GIVEN, MISSED, REFUSED
from campit.cmp_health.med_pass import correct_dose, record_dose, write_missed_doses
from campit.cmp_health.medicines import accept, take_over
from campit.setup.sample_data import delete_documents
from campit.tests.clock import at
from campit.tests.people import make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once

DOSE, MEDICATION, SWITCH = "Cmp Medication Dose", "Cmp Medication", "enable_health_center"


class TestTwoNurses(RaceTestCase):
	def setUp(self):
		super().setUp()
		self.was_on = frappe.db.get_single_value("Cmp Settings", SWITCH)
		frappe.db.set_single_value("Cmp Settings", SWITCH, 1)
		self.nurses = [make_user("Camp Nurse") for _number in range(2)]
		self.users += self.nurses
		self.today = nowdate()
		self.week = self.make_session(start_date=add_days(self.today, -2), end_date=add_days(self.today, 2))
		[self.anna] = self.make_people("Anna")
		self.place = make_registration(self.week, self.anna, override_reason="Yes")
		make_check_in(self.place, arrived_on=self.moment("07:00"))
		self.orders = []

	def delete_all(self):
		frappe.db.rollback()
		people = {"person": ("in", self.people)}
		for doctype in (DOSE, MEDICATION, "Cmp Health Profile", "Cmp Check In"):
			delete_documents(doctype, people)
		delete_documents("Cmp Standing Order", {"name": ("in", self.orders)})
		frappe.db.set_single_value("Cmp Settings", SWITCH, self.was_on)
		frappe.db.commit()
		super().delete_all()

	def moment(self, time: str):
		return get_datetime(f"{self.today} {time}")

	def make_copy(self) -> Document:
		return make_medication(
			self.anna.name,
			registration=self.place.name,
			event=self.week.name,
			status="Accepted",
			first_dose_on=self.moment("08:00"),
			at_breakfast=1,
			count_received=5,
			count_left=5,
			count_per_dose=1,
		)

	def run_as_nurses(self, *calls, is_strict: bool) -> list:
		"""Each call by another nurse, at five past eight."""
		frappe.db.commit()

		def run(nurse, call):
			frappe.set_user(nurse)
			return call()

		with at(self.moment("08:05")):
			results = run_at_once(
				*(partial(run, nurse, call) for nurse, call in zip(self.nurses, calls, strict=True)),
				is_strict=is_strict,
			)
		# To see what the others stored.
		frappe.db.rollback()
		return results

	def assert_one_refused(self, results: list, words: str = "recorded this at") -> None:
		refused = [result for result in results if isinstance(result, Exception)]
		self.assertEqual(len(refused), 1, results)
		self.assertIsInstance(refused[0], frappe.ValidationError)
		self.assertIn(words, str(refused[0]))

	def test_one_dose_for_two_nurses_with_the_same_and_with_another_status(self):
		def race(is_strict: bool):
			for status, reason in ((GIVEN, None), (REFUSED, "Asleep")):
				copy = self.make_copy()
				give = partial(record_dose, copy.name, self.today, "Breakfast")
				results = self.run_as_nurses(
					give, partial(give, status=status, reason=reason), is_strict=is_strict
				)
				self.assert_one_refused(results)
				[dose] = frappe.get_all(
					DOSE, filters={"medication": copy.name}, fields=["status", "count_used"]
				)
				self.assertEqual(copy.reload().count_left, 5 - dose.count_used)

		self.run_in_each_mode(race)

	def test_two_corrections_of_one_dose(self):
		def race(is_strict: bool):
			copy = self.make_copy()
			with at(self.moment("08:01")), self.set_user(self.nurses[0]):
				dose = record_dose(copy.name, self.today, "Breakfast")["recorded"]["dose"]
			correct = partial(correct_dose, dose, MISSED, None)
			results = self.run_as_nurses(
				partial(correct, "Not her"), partial(correct, "Asleep"), is_strict=is_strict
			)
			self.assert_one_refused(results)
			self.assertEqual(copy.reload().count_left, 5, "Given back once")

		self.run_in_each_mode(race)

	def test_the_nurse_and_the_job_at_once(self):
		copy = self.make_copy()
		frappe.db.commit()

		def give():
			frappe.set_user(self.nurses[0])
			return record_dose(copy.name, self.today, "Breakfast")

		with at(self.moment("14:05")):
			results = run_at_once(give, write_missed_doses)
			write_missed_doses()
		self.assertEqual([result for result in results if isinstance(result, Exception)], [])
		frappe.db.rollback()
		doses = frappe.get_all(DOSE, filters={"medication": copy.name}, fields=["name", "status", "corrects"])
		corrected = {dose.corrects for dose in doses}
		self.assertEqual([dose.status for dose in doses if dose.name not in corrected], [GIVEN])
		self.assertEqual(copy.reload().count_left, 4)

	def test_the_last_dose_that_the_doctor_allows(self):
		make_profile(self.anna.name, otc_permission="Yes")

		def race(is_strict: bool):
			order = {
				"doctype": "Cmp Standing Order",
				"medication_name": f"Tea {is_strict}",
				"max_doses_per_day": 1,
			}
			order = frappe.get_doc(order).insert().name
			self.orders.append(order)
			give = partial(record_as_needed, self.anna.name, "Cough", standing_order=order)
			keys = [frappe.generate_hash(length=20) for _nurse in self.nurses]
			results = self.run_as_nurses(*(partial(give, dose_key=key) for key in keys), is_strict=is_strict)
			self.assert_one_refused(results, "last 24 hours: 1")

		self.run_in_each_mode(race)

	def test_one_copy_for_two_nurses_at_the_table(self):
		def race(is_strict: bool):
			row = make_medication(self.anna.name)
			first = str(self.moment("18:00"))
			take = partial(accept, self.place.name, row.name, first, 5, 1, str(row.modified))
			results = self.run_as_nurses(take, take, is_strict=is_strict)
			self.assert_one_refused(results, "changed this in the meantime")
			self.assertEqual(frappe.db.count(MEDICATION, {"family_medication": row.name}), 1)

		self.run_in_each_mode(race)

	def test_two_taps_on_take_over(self):
		row = make_medication(self.anna.name, at_breakfast=1)
		self.make_copy().db_set("family_medication", row.name)
		following = self.make_session(start_date=add_days(self.today, 3), end_date=add_days(self.today, 6))
		following = make_registration(following, self.anna, override_reason="Yes")
		following.db_set("event", self.week.name)
		take = partial(take_over, following.name, f"{add_days(self.today, 1)} 18:00")
		results = self.run_as_nurses(take, take, is_strict=True)
		self.assertEqual(sorted(len(result) for result in results), [0, 1], results)
