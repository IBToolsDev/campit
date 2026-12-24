# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rules of the allocation that hold for every account, tried on random ones. The seed is fixed, so that a failure
comes back.
"""

import random

import frappe
from frappe.tests import UnitTestCase

from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING
from campit.cmp_money.account import HOUSEHOLD, allocate, get_balance, is_own, share_out
from campit.cmp_money.amounts import round_money
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_person

SEED = 2026
ACCOUNTS = 400
CHANGES = 60


def make_account(pick: random.Random) -> tuple[list[frappe._dict], list[frappe._dict]]:
	"""(payments, lines) as `account.get_payments` and `account.get_lines` give them."""
	orders = ["A", "B", None]
	lines = []
	for number in range(pick.randint(0, 6)):
		share = pick.choice([0, pick.randint(1, 60000) / 100])
		first_part = pick.choice([share, min(share, pick.randint(1, 20000) / 100)])
		lines.append(
			frappe._dict(
				name=f"L{number}",
				share=share,
				first_part=first_part,
				order_key=pick.choice(orders),
				group_reservation=pick.choice([None, None, "G"]),
			)
		)
	payments = [
		frappe._dict(
			money=pick.choice([0, pick.randint(1, 90000) / 100]),
			order_key=pick.choice(orders),
			group_reservation=pick.choice([None, None, "G"]),
		)
		for _number in range(pick.randint(0, 5))
	]
	return payments, lines


class TestRandomAccounts(UnitTestCase):
	def test_what_holds_for_every_account(self):
		pick = random.Random(SEED)
		for number in range(ACCOUNTS):
			payments, lines = make_account(pick)
			with self.subTest(number, payments=payments, lines=lines):
				parts = share_out(payments, lines)
				self.assertEqual(share_out(payments, lines), parts)
				for line in lines:
					self.assertTrue(0 <= parts[line.name] <= line.share)
				# Money is left only when nothing is open, and nothing is open while money is left.
				money, owed = (
					round_money(sum(row[field] for row in rows))
					for rows, field in ((payments, "money"), (lines, "share"))
				)
				self.assertEqual(round_money(sum(parts.values())), min(money, owed))
				self.check_order(payments, lines, parts)

	def check_order(self, payments: list, lines: list, parts: dict):
		"""Deposits come before the rest, and the own lines of the last payment before the others."""
		if not payments:
			return
		last = payments[-1]
		added = {
			name: round_money(part - before)
			for (name, part), before in zip(
				parts.items(), share_out(payments[:-1], lines).values(), strict=True
			)
		}
		self.assertGreaterEqual(min(added.values(), default=0), 0)
		own = [line for line in lines if is_own(last, line)]
		others = [line for line in lines if line not in own]
		if any(added[line.name] for line in others):
			self.assertTrue(all(parts[line.name] == line.share for line in own))
		for some in (own, others):
			is_deposit_open = any(parts[line.name] < line.first_part for line in some)
			is_rest_paid = any(parts[line.name] > line.first_part and added[line.name] for line in some)
			self.assertFalse(is_deposit_open and is_rest_paid)


class TestRandomChanges(MoneyTestCase):
	"""One family and what an office does with it, in a random sequence."""

	def test_the_stored_amounts_fit_the_money_after_each_change(self):
		pick = random.Random(SEED)
		weeks = [
			self.make_week(price, first, deposit_amount=deposit, cancellation_fee=fee)
			for price, first, deposit, fee in ((300, 30, 100, 50), (199.99, 40, 0, 0), (450, 50, 60.5, 500))
		]
		self.registrations, self.payments = [], []
		for number in range(CHANGES):
			change = pick.choice(
				[
					self.add,
					self.pay_some,
					self.pay_some,
					self.refund,
					self.cancel,
					self.reinstate,
					self.adjust,
				]
			)
			change(pick, weeks)
			with self.subTest(number, change=change.__name__):
				self.check()

	def add(self, pick: random.Random, weeks: list):
		camper = make_person("Dora", 10)
		self.registrations.append(self.register(pick.choice(weeks), camper).name)

	def pay_some(self, pick: random.Random, weeks: list):
		self.payments.append(self.pay(pick.randint(1, 50000) / 100).name)

	def refund(self, pick: random.Random, weeks: list):
		if self.payments:
			payment = frappe.get_doc("Cmp Payment", pick.choice(self.payments))
			left = round(100 * (payment.amount - payment.refund_amount))
			payment.save_by_code(refund_amount=payment.refund_amount + pick.randint(0, left) / 100)

	def choose(self, pick: random.Random, is_cancelled: bool):
		documents = [frappe.get_doc("Cmp Registration", name) for name in self.registrations]
		documents = [document for document in documents if (document.status == CANCELLED) == is_cancelled]
		return pick.choice(documents) if documents else None

	def cancel(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			had = registration.amount_paid
			registration.cancel("Sick")
			self.assertLessEqual(registration.cancellation_fee, had)

	def reinstate(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=True):
			registration.reinstate()

	def adjust(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			registration.save_by_code(adjustment=pick.randint(-40000, 10000) / 100)

	def get_stored(self) -> list[frappe._dict]:
		fields = ["name", "status", "amount_due", "amount_paid", "cancellation_fee", "payment_status"]
		return frappe.get_all("Cmp Registration", {"household": self.household.name}, fields, order_by="name")

	def check(self):
		rows, balance = self.get_stored(), get_balance(HOUSEHOLD, self.household.name)
		paid = round_money(sum(row.amount_paid for row in rows))
		self.assertEqual(paid, min(balance.paid, balance.owed))
		self.assertEqual(round_money(balance.paid - balance.owed), balance.credit - balance.balance)
		for row in rows:
			self.assertNotEqual(row.status, PENDING)
			owed = row.amount_due
			if row.status == CANCELLED:
				owed = min(row.cancellation_fee, row.amount_due)
			self.assertTrue(0 <= row.amount_paid <= owed, row)
			if row.status == CONFIRMED:
				status = "Unpaid" if row.amount_paid < owed else "Paid" if owed else ""
				self.assertEqual(row.payment_status or "", status, row)
		allocate(HOUSEHOLD, self.household.name)
		self.assertEqual(self.get_stored(), rows)
