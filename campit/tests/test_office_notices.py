# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the camp office hears and counts of what waits for it."""

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.numbers import get_waiting_card
from campit.cmp_camp.sending import send_order
from campit.inquiries import send_inquiry
from campit.tests.people import make_person, make_user


class TestOfficeNotices(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		for what in ("registrations_wait", "inquiries_wait"):
			frappe.cache.delete(frappe.cache.make_key(f"campit_{what}:office"))
		self.manager = make_user("Camp Office")

	def get_told(self) -> list[str]:
		return frappe.get_all("Notification Log", filters={"for_user": self.manager}, pluck="link")

	def register(self, session, **values) -> None:
		order_key = frappe.generate_hash(length=20)
		make_registration(session, make_person("Anna", 10), order_key=order_key, **values)
		send_order(order_key)

	def test_the_office_hears_once_a_day_of_registrations_that_wait(self):
		self.register(make_open_session())
		self.assertEqual(self.get_told(), [])
		approval = make_open_session(sign_up_requires_approval=1)
		self.register(approval)
		self.register(approval)
		self.assertEqual(self.get_told(), ["/desk/cmp-registration?status=Pending"])

	def test_the_office_hears_of_a_new_inquiry(self):
		for name in frappe.get_all("Cmp Question Set", filters={"kind": "Inquiry"}, pluck="name"):
			frappe.db.set_value("Cmp Question Set", name, "kind", "Form")
		answers = {"organization": "Test Church", "phone": "+1 555 010 0123", "group_size": "30"}
		for email in ("sam@example.com", "ruth@example.com"):
			frappe.cache.delete(frappe.cache.make_key(f"campit_inquiry_reply:{email}"))
			with self.set_user("Guest"):
				send_inquiry("Sam Hill", email, answers)
		self.assertEqual(self.get_told(), ["/desk/cmp-form-response?kind=Inquiry&status=New"])

	def test_the_card_counts_who_waits_for_the_office(self):
		before = get_waiting_card()["value"]
		approval = make_open_session(sign_up_requires_approval=1)
		make_registration(approval, make_person("Anna", 10))
		held = make_registration(approval, make_person("Ben", 10))
		held.db_set("hold_expires_on", "2999-01-01 00:00:00")
		make_registration(make_open_session(), make_person("Cora", 10))

		card = get_waiting_card()
		self.assertEqual(card["value"], before + 1)
		self.assertEqual(card["route_options"]["status"], "Pending")
