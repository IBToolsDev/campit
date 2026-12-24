# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the gate and the cabins know from the health center: numbers and names of people, and nothing else."""

import frappe
from frappe.utils import now_datetime

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_health.counts import count_medicines, get_people_in_health_center
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_staff.test_duty import DutyTestCase


class TestCounts(DutyTestCase):
	def setUp(self):
		super().setUp()
		self.anna = self.make_camper()
		self.person = self.anna.attendee

	def visit(self, **values):
		visit = {
			"doctype": "Cmp Health Visit",
			"person": self.person,
			"event": self.week.name,
			"visit_on": now_datetime(),
			"complaint": "Tired",
			"status": "Open",
			**values,
		}
		return frappe.get_doc(visit).insert()

	def find(self) -> set[str]:
		return get_people_in_health_center([self.week.name])

	def test_only_an_open_visit_of_someone_who_is_here_counts(self):
		visit = self.visit()
		self.assertEqual(self.find(), set())
		check_in = make_check_in(self.anna)
		self.assertEqual(self.find(), {self.person})
		self.assertEqual(get_people_in_health_center([]), set())
		check_in.save_by_code(status=RELEASED)
		self.assertEqual(self.find(), set())

		make_check_in(self.anna)
		self.assertEqual(self.find(), {self.person})
		visit.db_set("status", "Closed")
		self.assertEqual(self.find(), set())

	def test_a_visit_of_last_summer_finds_nobody(self):
		"""Or a missing child would seem to be with the nurse."""
		make_check_in(self.anna)
		self.visit(event=self.make_running_week("Last Summer", -365, -360).name)
		self.visit(event=None)
		self.assertEqual(self.find(), set())

	def count(self) -> tuple:
		row = count_medicines([self.anna.name])[self.anna.name]
		self.assertEqual(list(row), ["to_accept", "with_nurse", "see_nurse"])
		return tuple(row.values())

	def test_the_medicines_of_each_camp_week(self):
		self.assertEqual(self.count(), (0, 0, False))
		family = [make_medication(self.person, medication_name=name) for name in ("One", "Two", "Three")]
		self.assertEqual(self.count(), (3, 0, False))
		copies = [
			make_medication(
				self.person,
				medication_name=medicine.medication_name,
				family_medication=medicine.name,
				registration=self.anna.name,
				status=status,
			)
			for medicine, status in zip(family, ("Accepted", "Refused"), strict=False)
		]
		self.assertEqual(self.count(), (1, 1, False))
		# What the nurse stopped is still in her cabinet, until it goes home.
		copies[0].db_set("status", "Stopped")
		self.assertEqual(self.count(), (1, 1, False))
		copies[0].db_set({"status": "Returned", "returned_on": now_datetime()})
		self.assertEqual(self.count(), (1, 0, False))

		later = self.make_camper("Ben", self.make_running_week("Canoe Trip", 6, 9))
		later.db_set("attendee", self.person)
		self.assertEqual(count_medicines([later.name])[later.name]["to_accept"], 3)

	def test_what_a_camper_carries_is_not_with_the_nurse(self):
		make_medication(self.person, registration=self.anna.name, status="Accepted", self_carry=1)
		self.assertEqual(self.count(), (0, 0, False))

	def test_an_open_question_of_the_review_sends_the_family_to_the_nurse(self):
		profile = make_profile(self.person)
		for status, is_asked in (("Not Reviewed", False), ("Reviewed", False), ("Needs Follow-Up", True)):
			profile.db_set("review_status", status)
			self.assertEqual(self.count(), (0, 0, is_asked), status)
