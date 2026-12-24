# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which staff need a check: the positions of a type, and the starter list."""

import frappe
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_staff.clearance import get_required_types
from campit.cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type import (
	STARTER_TYPES,
	get_positions,
	insert_starter_types,
)
from campit.tests.people import make_user

CHECK_TYPE = "Cmp Background Check Type"


def make_type(**values) -> Document:
	"""A new type for all staff, unless *values* say more."""
	name = f"Check {frappe.generate_hash(length=8)}"
	return frappe.get_doc({"doctype": CHECK_TYPE, "type": name, **values}).insert()


class TestStaffCheckType(IntegrationTestCase):
	def setUp(self):
		# Only the types of the test are required.
		frappe.db.set_value(CHECK_TYPE, {"is_active": 1}, "is_active", 0)
		frappe.clear_messages()

	def get_required(self, selection: str | None) -> list[str]:
		return [row.name for row in get_required_types(selection)]

	def test_a_new_type_is_a_background_check_for_all_staff(self):
		"""So that a tap too few asks for too much, and never for too little."""
		check_type = make_type()
		self.assertEqual(
			(check_type.kind, check_type.required_for, check_type.is_active),
			("Background Check", "All Staff", 1),
		)
		self.assertEqual(self.get_required("Cook"), [check_type.name])
		self.assertEqual(self.get_required(None), [check_type.name])

	def test_a_position_is_the_same_without_regard_to_case_and_spaces(self):
		check_type = make_type(required_for="Some Positions", positions=" Life  Guard \n\nWaterfront Lead\n")
		self.assertEqual(check_type.positions, "Life Guard\nWaterfront Lead")
		for selection in ("Life Guard", "lifeguard", " LIFEGUARD ", "waterfront lead"):
			with self.subTest(selection):
				self.assertEqual(self.get_required(selection), [check_type.name])
		for selection in ("Life", "Lifeguards", "Cook", "", None):
			with self.subTest(selection):
				self.assertEqual(self.get_required(selection), [])

	def test_a_type_that_is_off_or_not_required_is_needed_by_nobody(self):
		make_type(is_active=0)
		make_type(required_for="Not Required", positions="Cook")
		self.assertEqual(self.get_required("Cook"), [])

	def test_some_positions_need_a_name(self):
		for positions in (None, " \n "):
			self.assertRaisesRegex(
				frappe.ValidationError,
				"at least one position",
				make_type,
				required_for="Some Positions",
				positions=positions,
			)

	def test_a_name_that_no_camp_week_has_gives_a_warning(self):
		name, camper = f"Archery {frappe.generate_hash(length=6)}", f"Guest {frappe.generate_hash(length=6)}"
		selections = [{"selection": name, "is_staff": 1}, {"selection": camper}]
		make_open_session(selections=selections)
		frappe.clear_messages()
		make_type(required_for="Some Positions", positions=name.upper())
		self.assertEqual(frappe.get_message_log(), [])

		make_type(required_for="Some Positions", positions=f"{name}\n{camper}\n<b>Cook</b>")
		[message] = frappe.get_message_log()
		self.assertIn(camper, message["message"], "Campers are no staff")
		self.assertNotIn(name, message["message"])
		self.assertNotIn("<b>Cook", message["message"])

		self.assertIn(name, get_positions())
		self.assertNotIn(camper, get_positions())
		with self.set_user(make_user("Camp Treasurer")):
			self.assertRaises(frappe.PermissionError, get_positions)

	def test_the_starter_list_is_added_once_and_stays_as_the_camp_has_it(self):
		insert_starter_types()
		names = [values["type"] for values in STARTER_TYPES]
		self.assertEqual(frappe.db.count(CHECK_TYPE, {"name": ("in", names)}), 4)
		for values in STARTER_TYPES:
			with self.subTest(values["type"]):
				self.assertRegex(frappe.db.get_value(CHECK_TYPE, values["type"], "description"), "insurance")

		frappe.db.set_value(CHECK_TYPE, "Background Check", "valid_for_years", 5)
		insert_starter_types()
		self.assertEqual(frappe.db.get_value(CHECK_TYPE, "Background Check", "valid_for_years"), 5)
