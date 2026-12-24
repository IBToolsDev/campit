# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase

from campit.tests.people import make_user


def make_cabin(**values) -> Document:
	"""A new cabin with a name of its own, for boys and girls and without a limit unless *values* say more."""
	cabin = {"doctype": "Cmp Cabin", "room_name": f"Eagle {frappe.generate_hash(length=6)}", **values}
	return frappe.get_doc(cabin).insert(ignore_permissions=True)


class TestCabins(IntegrationTestCase):
	def test_the_office_makes_a_cabin_and_the_nurse_reads_it(self):
		with self.set_user(make_user("Camp Office")):
			cabin = frappe.get_doc({"doctype": "Cmp Cabin", "room_name": "Bear Den", "capacity": 10}).insert()
		self.assertEqual((cabin.name, cabin.gender, cabin.is_active), ("Bear Den", "Mixed", 1))

		with self.set_user(make_user("Camp Nurse")):
			self.assertEqual(frappe.get_list("Cmp Cabin", {"name": cabin.name}, pluck="name"), [cabin.name])
			self.assertFalse(frappe.has_permission("Cmp Cabin", "write", doc=cabin))

	def test_ages_and_grades_go_from_the_lower_to_the_higher_one(self):
		for values, words in (
			({"min_age": 10, "max_age": 8}, "age"),
			({"min_grade": "Grade 5", "max_grade": "Grade 3"}, "grade"),
			({"min_grade": "Grade 1", "max_grade": "Kindergarten"}, "grade"),
		):
			with self.subTest(values), self.assertRaises(frappe.ValidationError) as refusal:
				make_cabin(**values)
			self.assertIn(words, str(refusal.exception).lower())
		for values in (
			{"min_age": 10},
			{"max_age": 8},
			{"min_grade": "Grade 5"},
			{"max_grade": "Kindergarten"},
		):
			with self.subTest(values):
				make_cabin(**values)
