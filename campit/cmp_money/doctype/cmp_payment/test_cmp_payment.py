# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Payments: what the office records, and what a save of the form can't change any more."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.tests.money import MoneyTestCase, refund
from campit.tests.people import make_user
from campit.tests.test_navigation import set_payment_mode

RECEIPT = "campit.cmp_money.reminders.send_receipt"


class TestCmpPayment(MoneyTestCase):
	def record(self, profile: str = "Camp Office", **values):
		"""A payment that the office types in."""
		payment = {"household": self.household.name, "amount": 150, "payment_method": "Check", **values}
		with self.set_user(make_user(profile)):
			return frappe.get_doc({"doctype": "Cmp Payment", **payment}).insert()

	def get_receipts(self) -> list[str]:
		"""The payments for which a receipt is queued."""
		return [call.kwargs["payment"] for call in self.enqueue.call_args_list if call.args[0] == RECEIPT]

	def test_what_the_office_records_is_paid_at_once(self):
		registration = self.register(self.make_week(300))
		self.enqueue.reset_mock()
		payment = self.record(transaction_reference="1024")
		self.assertEqual((payment.status, getdate(payment.received_on)), ("Paid", getdate()))
		self.assertEqual(payment.received_by, payment.owner)
		self.assertEqual(payment.title, "Testfamily, 150.00")
		self.assertEqual(
			(payment.person, payment.payer_name, payment.email),
			(self.mother.name, "Ruth Testfamily", "ruth@example.com"),
		)
		self.assertEqual(self.get_money(registration), ("Confirmed", 150, "Unpaid"))
		self.assertEqual(self.get_receipts(), [payment.name])

	def test_a_grandparent_pays_with_a_name_only(self):
		payment = self.record(payer_name="Lois Hale", email="lois@example.com")
		self.assertEqual((payment.person, payment.payer_name), (None, "Lois Hale"))
		self.assertEqual(payment.email, "lois@example.com")
		church = make_organization()
		self.assertEqual(self.record(household=None, organization=church.name).payer_name, "Hill Chapel")

	def test_a_form_sends_nothing_that_only_code_knows(self):
		sent = {
			"status": "Refunded",
			"refund_amount": 20,
			"refunds": [{"amount": 20, "refunded_on": nowdate(), "reason": "Sent by a browser"}],
			"order_key": "x" * 32,
			"integration_request": "REQ-1",
			"fee_amount": 5,
			"received_by": self.user,
		}
		payment = self.record(**sent)
		for fieldname, value in sent.items():
			with self.subTest(fieldname):
				self.assertNotEqual(payment.get(fieldname), value)

	def test_what_cannot_be_is_refused(self):
		church = make_organization().name
		group = make_group(self.make_week(), 5).name
		for values, words in (
			({"amount": 0}, "above 0"),
			({"amount": -20}, "above 0"),
			({"household": None}, "Choose who paid"),
			({"organization": church}, "Choose who paid"),
			({"received_on": add_days(nowdate(), 1)}, "after today"),
			({"payment_method": "Online"}, "in the camp app"),
			({"household": None, "organization": church, "group_reservation": group}, "another organization"),
		):
			with self.subTest(values), self.assertRaises(frappe.ValidationError) as refusal:
				self.record(**values)
			self.assertIn(words, str(refusal.exception))

	def test_camp_finance_corrects_the_reference_and_nothing_else(self):
		payment = self.record()
		self.enqueue.reset_mock()
		with self.set_user(make_user("Camp Treasurer")):
			payment.reload().update(
				{
					"amount": 500,
					"household": None,
					"organization": make_organization().name,
					"status": "Cancelled",
					"payment_method": "Cash",
					"transaction_reference": "7",
					"received_on": add_days(nowdate(), -2),
					"notes": "Counted twice",
				}
			)
			payment.save()
		payment.reload()
		self.assertEqual(
			(payment.amount, payment.household, payment.organization), (150, self.household.name, None)
		)
		self.assertEqual((payment.status, payment.payment_method), ("Paid", "Cash"))
		self.assertEqual((payment.transaction_reference, payment.notes), ("7", "Counted twice"))
		self.assertEqual(payment.received_on, getdate(add_days(nowdate(), -2)))
		# One receipt is enough.
		self.assertEqual(self.get_receipts(), [])

	def test_a_payment_by_card_keeps_all_but_its_notes(self):
		payment = self.pay(150, payment_method="Online", transaction_reference="ch_1")
		payment.reload().update({"payment_method": "Cash", "transaction_reference": "7", "notes": "Called"})
		payment.save()
		self.assertEqual((payment.payment_method, payment.transaction_reference), ("Online", "ch_1"))
		self.assertEqual(payment.reload().notes, "Called")
		check = self.pay(20)
		check.payment_method = "Online"
		self.assertRaises(frappe.ValidationError, check.save)

	def test_a_form_changes_no_refund(self):
		payment = self.record()
		refund(payment, 20)
		payment = frappe.get_doc("Cmp Payment", payment.name)
		payment.refunds[0].amount = 1
		payment.append("refunds", {"amount": 5, "refunded_on": nowdate(), "reason": "Sent by a browser"})
		payment.save()
		payment.reload()
		self.assertEqual(([row.amount for row in payment.refunds], payment.refund_amount), ([20], 20))

	def test_a_refund_is_never_more_than_the_payment(self):
		payment = self.pay(150)
		self.assertRaises(frappe.ValidationError, refund, payment, 150.01)

	def test_only_the_office_and_the_treasurer_have_payments(self):
		payment = self.record()
		rights = {
			profile: [
				frappe.has_permission("Cmp Payment", right, doc=payment.name, user=make_user(profile))
				for right in ("read", "write", "delete")
			]
			for profile in ("Camp Office", "Camp Treasurer", "Camp Nurse", "Camp Counselor", "Camp Family")
		}
		self.assertEqual(rights.pop("Camp Office"), [True, True, False])
		self.assertEqual(rights.pop("Camp Treasurer"), [True, True, False])
		self.assertEqual({tuple(found) for found in rights.values()}, {(False, False, False)})

	def test_free_camp_takes_no_money(self):
		payment = self.pay(150)
		set_payment_mode("Free")
		self.assertRaises(frappe.ValidationError, self.record)
		self.assertRaises(frappe.ValidationError, payment.reload().save)
		# A charge is a fact in every mode.
		self.assertEqual(self.pay(20).status, "Paid")

	def test_a_new_name_of_the_family_is_on_its_payments(self):
		payment, church = self.pay(1150), make_organization()
		other = self.pay(20, church)
		self.household.reload().family_name = "Hale"
		self.household.save()
		church.organization_name = "Hope Chapel"
		church.save()
		self.assertEqual(
			[row.reload().title for row in (payment, other)], ["Hale, 1,150.00", "Hope Chapel, 20.00"]
		)
