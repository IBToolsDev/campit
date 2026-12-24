# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rules of the allocation that hold for every account, tried on random ones. The seed is fixed, so that a failure
comes back.
"""

import random
from collections import defaultdict
from collections.abc import Callable
from functools import partial

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_organization
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING
from campit.cmp_money.account import (
	LINE_LINKS,
	PAID_FIELDS,
	allocate,
	get_balance,
	is_own,
	share_out,
	was_owed_after,
)
from campit.cmp_money.amounts import round_money
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_household, make_person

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
				owed_since=pick.choice([None, pick.randint(0, 5)]),
			)
		)
	payments = [
		frappe._dict(
			money=pick.choice([0, pick.randint(1, 90000) / 100]),
			order_key=pick.choice(orders),
			group_reservation=pick.choice([None, None, "G"]),
			counted_at=number,
		)
		for number in range(pick.randint(0, 5))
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
		"""The last payment goes to its own lines before the others, in both first to those that were owed when it
		came and then to the later ones in turn, and in each of these groups to the deposits before the rest.
		"""
		if not payments:
			return
		last, before = payments[-1], share_out(payments[:-1], lines)
		added = {name: round_money(part - before[name]) for name, part in parts.items()}
		self.assertGreaterEqual(min(added.values(), default=0), 0)
		by_turn = defaultdict(list)
		for line in lines:
			by_turn[not is_own(last, line), was_owed_after(line, last) and line.owed_since].append(line)
		groups = [by_turn[turn] for turn in sorted(by_turn)]
		for number, group in enumerate(groups):
			if any(added[line.name] for later in groups[number + 1 :] for line in later):
				self.assertTrue(all(parts[line.name] == line.share for line in group))
			is_deposit_open = any(parts[line.name] < line.first_part for line in group)
			is_rest_paid = any(parts[line.name] > line.first_part and added[line.name] for line in group)
			self.assertFalse(is_deposit_open and is_rest_paid)


class TestRandomChanges(MoneyTestCase):
	"""One family, the household to which its campers can move, a church that helps, and what an office does with
	them in a random sequence.
	"""

	def test_the_stored_amounts_fit_the_money_after_each_change(self):
		pick = random.Random(SEED)
		self.other = make_household("Otherfamily", {make_person("Peter", 41).name: "Adult"})
		self.church = make_organization()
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
					self.award,
					self.set_sponsor,
					self.church_pays,
					self.move,
				]
			)
			change(pick, weeks)
			with self.subTest(number, change=change.__name__):
				self.check()

	def add(self, pick: random.Random, weeks: list):
		camper = make_person("Dora", 10).name
		self.household.reload().append("members", {"member": camper, "household_role": "Child"})
		self.household.save()
		self.registrations.append(self.register(pick.choice(weeks), frappe._dict(name=camper)).name)

	def pay_some(self, pick: random.Random, weeks: list):
		account = pick.choice([self.household, self.household, self.other])
		self.payments.append(self.pay(pick.randint(1, 50000) / 100, account).name)

	def church_pays(self, pick: random.Random, weeks: list):
		self.payments.append(self.pay(pick.randint(1, 30000) / 100, self.church).name)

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
			had = round_money(registration.amount_paid + registration.sponsor_paid)
			registration.cancel("Sick")
			self.assertLessEqual(registration.cancellation_fee, had)

	def reinstate(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=True):
			registration.reinstate()

	def adjust(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			registration.save_by_code(adjustment=pick.randint(-40000, 10000) / 100)

	def award(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			registration.award_aid(pick.randint(0, round(100 * registration.amount_due)) / 100)

	def set_sponsor(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			total = round(100 * (registration.amount_due + registration.sponsor_amount))
			registration.set_sponsor(self.church.name if total else None, pick.randint(0, total) / 100)

	def move(self, pick: random.Random, weeks: list):
		if registration := self.choose(pick, is_cancelled=False):
			camper = frappe.get_doc("Cmp Person", registration.attendee)
			camper.family = (self.other if camper.family == self.household.name else self.household).name
			camper.save()

	def get_stored(self) -> list[frappe._dict]:
		fields = [
			"name",
			"household",
			"status",
			"amount_due",
			"amount_paid",
			"sponsor",
			"sponsor_amount",
			"sponsor_paid",
			"cancellation_fee",
			"payment_status",
		]
		filters = {"name": ("in", self.registrations)}
		return frappe.get_all("Cmp Registration", filters, fields, order_by="name")

	def check(self):
		rows = self.get_stored()
		for row in rows:
			self.assertNotEqual(row.status, PENDING)
			family, sponsor = row.amount_due, row.sponsor_amount
			if row.status == CANCELLED:
				family = min(row.cancellation_fee, family)
				sponsor = min(round_money(row.cancellation_fee - family), sponsor)
			self.assertTrue(0 <= row.amount_paid <= family, row)
			self.assertTrue(0 <= row.sponsor_paid <= sponsor, row)
			if row.status == CONFIRMED:
				is_open = row.amount_paid < family or row.sponsor_paid < sponsor
				status = "Unpaid" if is_open else "Paid" if family or sponsor else ""
				self.assertEqual(row.payment_status or "", status, row)

		for account in (self.household, self.other, self.church):
			link, field = LINE_LINKS[account.doctype], PAID_FIELDS[account.doctype]
			balance = get_balance(account.doctype, account.name)
			paid = round_money(sum(row[field] for row in rows if row[link] == account.name))
			# What came in is a share of a registration or a credit, and a credit only when nothing is open.
			self.assertEqual(paid, min(balance.paid, balance.owed))
			self.assertEqual(balance.paid, round_money(paid + balance.credit))
			self.assertEqual(balance.owed, round_money(paid + balance.balance))
			allocate(account.doctype, account.name)
		self.assertEqual(self.get_stored(), rows)


class TestSameFacts(MoneyTestCase):
	def test_it_does_not_matter_what_the_office_types_first(self):
		"""The day of a payment and the start of a camp week count. Only a cancellation looks at what is paid then."""
		pick = random.Random(SEED)
		weeks = [
			self.make_week(price, first, deposit_amount=deposit)
			for price, first, deposit in ((300, 30, 100), (199.99, 40, 0), (450, 50, 60.5))
		]
		first = self.type_in(weeks, lambda steps: steps[0])
		self.assertEqual(first[-1], [(409.49, 0), (0, 0)])
		for _number in range(8):
			self.assertEqual(self.type_in(weeks, pick.choice), first)

	def type_in(self, weeks: list, choose: Callable[[list], tuple]) -> list:
		"""What is stored of a new family after the same facts. *choose* picks the next one."""
		family = make_household("Testfamily", {make_person("Ruth", 40).name: "Adult"})
		church, camper, made = make_organization(), make_person("Anna", 10), {}

		def register(number: int):
			made[number] = self.register(weeks[number], camper, household=family.name, source=DESK).name

		def pay(name: str, amount: float, days: int, account=family):
			made[name] = self.pay(amount, account, received_on=add_days(nowdate(), days)).name

		def change(doctype: str, name, method: str, *arguments):
			getattr(frappe.get_doc(doctype, made[name]), method)(*arguments)

		change_registration = partial(change, "Cmp Registration")
		steps = [
			*((None, partial(register, number)) for number in range(3)),
			(None, partial(pay, "check", 120, -3)),
			(None, partial(pay, "cash", 280, -1)),
			(None, partial(pay, "church", 150, -2, church)),
			(0, partial(change_registration, 0, "award_aid", 50)),
			(1, partial(change_registration, 1, "set_sponsor", church.name, 150)),
			(2, partial(change_registration, 2, "adjust", -30.5, "Works in the kitchen")),
			("cash", partial(change, "Cmp Payment", "cash", "record_refund", 90, "Too much")),
		]
		while steps:
			step = choose([step for step in steps if step[0] is None or step[0] in made])
			steps.remove(step)
			step[1]()

		fields = ("status", "amount_due", "amount_paid", "sponsor_paid", "payment_status")
		return [
			*(self.get_money(made[number], *fields) for number in range(3)),
			[self.get_totals(family), self.get_totals(church)],
		]
