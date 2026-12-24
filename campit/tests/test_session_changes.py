# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A change of a camp week that families registered for: the office reads whom it touches."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.tests.people import make_person


def on(first: int, last: int) -> dict:
	return {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), last)}


class TestSessionChanges(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		selections = [{"selection": "Camper"}, {"selection": "Commuter"}]
		self.week = make_open_session(title="Snow Week", capacity=5, selections=selections, **on(40, 45))
		self.anna, self.ben = make_person("Anna", 10), make_person("Ben", 10)
		for person in (self.anna, self.ben):
			make_registration(self.week, person)
		frappe.clear_messages()

	def tearDown(self):
		frappe.clear_messages()
		frappe.db.after_commit.reset()
		super().tearDown()

	def change(self, **values) -> str:
		"""What the office reads after it saves the camp week with *values*."""
		frappe.clear_messages()
		week = frappe.get_doc("Cmp Session", self.week.name)
		week.update(values).save()
		return " ".join(str(message.get("message")) for message in frappe.local.message_log)

	def test_new_days_name_who_is_then_in_two_camp_weeks(self):
		other = make_open_session(title="Ski Week", **on(60, 65))
		make_registration(other, self.anna)
		said = self.change(**on(62, 66))
		self.assertIn("Registered for this camp week: 2", said)
		self.assertIn(f"on these days: {self.anna.full_name}.", said)
		self.assertNotIn(self.ben.full_name, said)
		self.assertIn(f"/desk/cmp-message/new?send_to=Session&amp;event={self.week.name}", said)

	def test_fewer_places_than_campers_and_unpublishing_are_said(self):
		self.assertIn("more than the Capacity of 1", self.change(capacity=1))
		self.assertIn("no longer shows", self.change(publish=0))

	def test_a_change_that_touches_nobody_says_nothing(self):
		self.assertEqual(self.change(description="Bring boots.", capacity=2), "")
		empty = make_open_session(title="Empty Week", **on(80, 85))
		self.week = empty
		self.assertEqual(self.change(**on(81, 85)), "")

	def test_a_selection_in_use_is_not_removed(self):
		rows = frappe.get_doc("Cmp Session", self.week.name).selections
		self.assertRaisesRegex(frappe.ValidationError, "as <strong>Camper", self.change, selections=rows[1:])
		self.change(selections=rows[:1])
