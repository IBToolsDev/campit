# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office does: register a camper, move a registration to another camp week, approve several."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	get_comments,
	make_open_session,
	make_registration,
)
from campit.office import approve_registrations, get_exceptions, register_camper
from campit.tests.people import make_household, make_person, make_user


def make_week(weeks: int = 1, **values):
	"""A camp week that starts in *weeks* weeks, so that two of them never share a day."""
	start = add_days(nowdate(), 7 * weeks)
	return make_open_session(start_date=start, end_date=add_days(start, 4), **values)


def get_value(registration: str, field: str):
	return frappe.db.get_value("Cmp Registration", registration, field)


def register(session, attendee, **values) -> str:
	return register_camper(session.name, attendee.name, frappe.generate_hash(length=20), **values)


class OfficeTestCase(RegistrationTestCase):
	def setUp(self):
		super().setUp()
		self.office = make_user("Camp Office")
		frappe.set_user(self.office)
		self.addCleanup(frappe.set_user, "Administrator")

	def make_child(self):
		with self.set_user("Administrator"):
			return make_person("Anna", 10)


class TestRegisteringACamper(OfficeTestCase):
	def test_the_parent_of_the_household_registers_the_child(self):
		with self.set_user("Administrator"):
			mother, child = make_person("Ruth", 40), make_person("Anna", 10)
			household = make_household(
				"Testfamily", {mother.name: "Adult", child.name: "Child"}, primary_contact=mother.name
			)
			session = make_week(selections=[{"selection": "Camper"}])
		name = register(session, child, household=household.name, selection="Camper")

		self.assertEqual(
			[get_value(name, field) for field in ("source", "person", "household", "status")],
			["Office", mother.name, household.name, "Confirmed"],
		)

	def test_a_closed_camp_week_takes_a_camper_only_with_a_reason(self):
		with self.set_user("Administrator"):
			session = make_week(allow_sign_ups=0)
		child = self.make_child()
		self.assertTrue(get_exceptions(session.name, child.name, "Camper")["is_reason_required"])
		self.assertRaisesRegex(frappe.ValidationError, "not open", register, session, child)

		name = register(session, child, selection="Camper", override_reason="Called before we closed")
		self.assertEqual(
			(get_value(name, "status"), get_value(name, "overridden_by")), ("Confirmed", self.office)
		)

	def test_a_full_camp_week_puts_a_camper_on_the_waitlist_without_a_reason(self):
		with self.set_user("Administrator"):
			session = make_week(capacity=1)
			make_registration(session, self.make_child())
		child = self.make_child()
		found = get_exceptions(session.name, child.name, "Camper")

		self.assertEqual((len(found["passes"]), found["is_reason_required"]), (1, False))
		self.assertEqual(get_value(register(session, child, selection="Camper"), "status"), "Waitlisted")

	def test_no_reason_passes_a_second_camp_week_on_the_same_days(self):
		with self.set_user("Administrator"):
			first, second = make_week(), make_week()
		child = self.make_child()
		register(first, child, selection="Camper")

		self.assertIn("another camp week", get_exceptions(second.name, child.name)["refusal"])
		self.assertRaises(
			frappe.ValidationError, register, second, child, selection="Camper", override_reason="Please"
		)

	def test_a_family_cannot_register_as_the_office(self):
		with self.set_user("Administrator"):
			session, family = make_week(), make_user("Camp Family")
		child = self.make_child()
		with self.set_user(family):
			self.assertRaises(frappe.PermissionError, register, session, child)
			self.assertRaises(frappe.PermissionError, get_exceptions, session.name, child.name)
			self.assertRaises(frappe.PermissionError, approve_registrations, [])


class TestMoving(OfficeTestCase):
	def setUp(self):
		super().setUp()
		with self.set_user("Administrator"):
			self.old = make_week(1, capacity=1, items=[{"item": "Shirt"}, {"item": "Canoe"}])
			self.new = make_week(2, capacity=1, items=[{"item": "Shirt"}])

	def place(self, session, **values):
		with self.set_user("Administrator"):
			return make_registration(session, self.make_child(), **values)

	def move(self, registration, session=None, **values):
		moved = frappe.get_doc("Cmp Registration", registration.name)
		return moved.move((session or self.new).name, **values)

	def test_the_old_place_goes_to_the_waitlist_and_the_family_gets_one_message(self):
		registration = self.place(self.old)
		waiting = self.place(self.old)
		with patch("frappe.enqueue") as enqueue:
			self.move(registration)

		self.assertEqual(get_value(registration.name, "event"), self.new.name)
		self.assertEqual(get_value(waiting.name, "status"), "Confirmed")
		kinds = {
			call.kwargs["kind"]
			for call in enqueue.call_args_list
			if call.kwargs.get("registration") == registration.name
		}
		self.assertEqual((kinds, enqueue.call_count), ({"Moved"}, 2))

	def test_a_full_camp_week_takes_a_move_only_with_a_reason(self):
		self.place(self.new)
		registration = self.place(self.old)
		found = get_exceptions(self.new.name, registration.attendee, "Camper", registration.name)

		self.assertTrue(found["is_reason_required"])
		self.assertRaisesRegex(frappe.ValidationError, "no free place", self.move, registration)
		self.move(registration, override_reason="Stays with her cousin")
		self.assertEqual(
			[get_value(registration.name, field) for field in ("status", "override_reason", "overridden_by")],
			["Confirmed", "Stays with her cousin", self.office],
		)

	def test_an_old_reason_does_not_pass_the_new_camp_week(self):
		self.place(self.new)
		registration = self.place(self.old, override_reason="Late call")
		self.assertRaises(frappe.ValidationError, self.move, registration)

	def test_what_the_new_camp_week_offers_stays_and_the_rest_is_named(self):
		items = [{"item": "Shirt", "my_quantity": 1}, {"item": "Canoe", "my_quantity": 2}]
		registration = self.place(self.old, items=items)
		answer = {"doctype": "Cmp Answer", "parenttype": registration.doctype, "parent": registration.name}
		answer = {**answer, "parentfield": "answers", "idx": 1, "question": "why", "label": "Why camp?"}
		frappe.get_doc({**answer, "answer": "He is lonely"}).db_insert()
		left_out = self.move(registration)

		moved = frappe.get_doc("Cmp Registration", registration.name)
		self.assertEqual([row.item for row in moved.items], ["Shirt"])
		self.assertEqual(left_out, "Left out: Canoe, Why camp?: He is lonely.")
		self.assertIn(self.new.title, moved.title)
		# The answer goes on in the notes. Camp Finance reads the comments.
		self.assertIn(left_out, moved.notes)
		comments = get_comments(moved)
		self.assertIn(self.new.title, comments)
		self.assertNotIn("lonely", comments)

	def test_a_cancelled_registration_and_a_stranger_move_nothing(self):
		registration = self.place(self.old)
		with self.set_user("Administrator"):
			frappe.get_doc("Cmp Registration", registration.name).cancel("Ill")
			family = make_user("Camp Family")
		self.assertRaisesRegex(frappe.ValidationError, "Reinstate", self.move, registration)
		with self.set_user(family):
			self.assertRaises(frappe.PermissionError, self.move, registration)


class TestApprovingSeveral(OfficeTestCase):
	def test_what_can_be_approved_is_and_the_rest_is_named(self):
		with self.set_user("Administrator"):
			session = make_week(sign_up_requires_approval=1)
			waiting = make_registration(session, self.make_child())
			done = make_registration(session, self.make_child(), by_code=False)
		found = approve_registrations([waiting.name, done.name])

		self.assertEqual(found["approved"], 1)
		self.assertEqual(get_value(waiting.name, "status"), "Confirmed")
		self.assertIn(done.title, found["refused"][0])
