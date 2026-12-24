# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a family and the leader of a group see of money and pay, and what stays hidden from everyone else."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.account_page import (
	get_account,
	get_placed_order,
	get_statement,
	pay,
	pay_for_group,
	pay_order,
	save_payment_plan,
)
from campit.checkout import cancel_checkout, confirm_payment
from campit.cmp_camp.audiences import get_owing
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK
from campit.cmp_camp.household import get_account_readers
from campit.cmp_money.reminders import get_adults
from campit.cmp_money.statements import get_camp_statement
from campit.groups import get_groups
from campit.home import CANCEL_REASONS, cancel_registration, get_home, get_pass
from campit.orders import get_quote
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_checkout import log_charge
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_orders import make_line
from campit.www import camp_app

CARE = {"item": "Before Care", "price": 20}


class FamilyMoneyTestCase(MoneyTestCase):
	def setUp(self):
		super().setUp()
		self.lodger = make_user("Camp Family")
		paul = make_person("Paul", 30, user=self.lodger)
		self.household.append("members", {"member": paul.name, "household_role": "Other Adult"})
		self.household.save()
		self.other_leader = make_user("Camp Family")
		make_person("Lee", 40, user=self.other_leader)

	def call(self, method, *args, user: str | None = None, **kwargs):
		with self.set_user(user or self.user):
			return method(*args, **kwargs)

	def get_card(self, registration, user: str | None = None) -> dict:
		cards = self.call(get_home, user=user)["cards"]
		return next(card for card in cards if card["registration"] == registration.name)


class TestFreeCamp(FamilyMoneyTestCase):
	def test_a_free_camp_reads_no_word_about_money(self):
		week = self.make_week(300)
		registration = self.register(week)
		make_group(week, 2, payer="Group Pays", leader=self.mother.name)
		set_payment_mode("Free")
		self.assertNotIn("account", self.call(get_home))
		self.assertFalse({"hold_expires_on", "pay_at", "cancelling"} & set(self.get_card(registration)))
		self.assertNotIn("account", self.call(get_groups)[0])

	def test_a_free_camp_has_no_account(self):
		set_payment_mode("Free")
		context = frappe._dict()
		self.call(camp_app.get_context, context)
		self.assertNotIn("has_account", context.boot["campit"])
		for method, arguments in (
			(get_account, ()),
			(get_statement, ()),
			(get_placed_order, ("a-key-of-an-order",)),
			(pay, ("Due",)),
			(pay_order, ("a-key-of-an-order",)),
			(save_payment_plan, ("Monthly",)),
			(pay_for_group, ("CGRP-0001",)),
		):
			with self.subTest(method.__name__):
				self.assertRaisesRegex(frappe.ValidationError, "Camp is free", self.call, method, *arguments)


class TestAccount(FamilyMoneyTestCase):
	def test_an_adult_reads_the_balance_and_what_it_is_made_of(self):
		week = self.make_week(300, 60, items=[CARE], title="Junior Week")
		self.register(week, items=[{"item": "Before Care", "my_quantity": 1}])
		self.pay(100, transaction_reference="1042")
		account = self.call(get_account)
		self.assertEqual((account["balance"], account["credit"], account["pay_now"]), (220, 0, 220))
		self.assertEqual(getdate(account["due_on"]), getdate(add_days(week.start_date, -14)))
		self.assertEqual(
			[(entry["kind"], entry["amount"]) for entry in account["entries"]],
			[("Charge", 300), ("Charge", 20), ("Payment", -100)],
		)
		self.assertEqual(account["entries"][0]["title"], "Anna Testfamily, Junior Week")
		[payment] = account["payments"]
		self.assertEqual(
			(payment["amount"], payment["method"], payment["reference"], payment["refund"]),
			(100, "Check", "1042", 0),
		)
		self.assertEqual(account["receipts"], "ruth@example.com")
		self.assertFalse(account["can_pay_online"])

	def test_what_is_due_today_is_due_now(self):
		"""On Home, on Account and on Done, where "by" and the date of today would sound as if there were time."""

		def get_due_everywhere(order: dict) -> list[tuple]:
			pages = (
				self.call(get_home)["account"],
				self.call(get_account),
				self.call(get_placed_order, order["order_key"]),
			)
			return [
				(page["pay_now"], page["due_on"], page["is_due_now"], page["is_deposit"]) for page in pages
			]

		week = self.make_week(300, 60, deposit_amount=50)
		order = self.order(make_line(self.anna, week))
		self.assertEqual(get_due_everywhere(order), [(50, nowdate(), True, True)] * 3)
		self.pay(50, order_key=order["order_key"])
		later = add_days(nowdate(), 46)
		self.assertEqual(get_due_everywhere(order), [(250, later, False, False)] * 3)

		# Done tells only of its own order.
		soon = self.order(make_line(self.ben, self.make_week(200, 5, deposit_amount=50)))
		self.assertEqual(
			get_due_everywhere(soon)[1:], [(450, nowdate(), True, False), (200, nowdate(), True, False)]
		)
		self.assertEqual(get_due_everywhere(order)[2], (250, nowdate(), True, False))
		self.pay(450)
		self.assertEqual(self.call(get_placed_order, order["order_key"])["due_on"], None)

	def test_nobody_else_reads_it(self):
		child = make_user("Camp Family")
		self.anna.reload().update({"user": child})
		self.anna.save()
		for user in (self.lodger, child, make_user("Camp Family")):
			for method, arguments in (
				(get_account, ()),
				(get_statement, ()),
				(save_payment_plan, ("Monthly",)),
			):
				with self.subTest(user=user, method=method.__name__):
					self.assertRaises(frappe.PermissionError, self.call, method, *arguments, user=user)
			context = frappe._dict()
			self.call(camp_app.get_context, context, user=user)
			self.assertFalse(context.boot["campit"]["has_account"])
		self.assertIsNone(self.call(get_home, user=self.lodger)["account"])

	def test_who_is_no_guardian_of_the_children_sees_none_of_it(self):
		"""An Adult from whom the office took the guardianship. The account names each child and their camp week."""
		user = make_user("Camp Family")
		dave = make_person("Dave", 40, user=user, primary_email="dave@example.com")
		self.household.reload().append("members", {"member": dave.name, "is_guardian": 0})
		self.household.members[-1].household_role = "Adult"
		self.household.save()
		order = self.order(make_line(self.anna, self.make_week(300)))
		self.pay(400)
		own = self.order(make_line(dave, self.make_week(100, 60)), user=user)
		later = self.make_week(50, 80)

		self.assertNotIn(dave.name, get_account_readers(self.household.name))
		self.assertRaises(frappe.PermissionError, self.call, get_account, user=user)
		self.assertRaises(frappe.PermissionError, self.call, get_statement, user=user)
		self.assertRaises(frappe.PermissionError, self.call, get_placed_order, order["order_key"], user=user)
		with self.set_user(user):
			self.assertRaises(
				frappe.PermissionError, get_camp_statement, "Cmp Household", self.household.name
			)
			self.assertEqual(get_quote({"lines": [make_line(dave, later)]})["credit"], 0)
		self.assertFalse(self.call(get_placed_order, own["order_key"], user=user)["has_account"])
		context = frappe._dict()
		self.call(camp_app.get_context, context, user=user)
		self.assertFalse(context.boot["campit"]["has_account"])
		self.assertIsNone(self.call(get_home, user=user)["account"])

		self.register(self.make_week(500, 90))
		self.assertEqual(get_owing(self.household.name), [(self.household.name, self.mother.name, 500)])
		self.assertEqual([row.person for row in get_adults(self.household.name)], [self.mother.name])

	def test_a_household_without_children_has_no_guardians(self):
		user = make_user("Camp Family")
		dave = make_person("Dave", 40, user=user)
		household = make_household("Couple", {dave.name: "Adult"})
		household.members[0].is_guardian = 0
		household.save()
		self.assertEqual(self.call(get_account, user=user)["balance"], 0)

	def test_a_family_spreads_the_balance_over_the_months(self):
		# 100 days before the start, 14 of them without a payment: 3 months.
		self.register(self.make_week(300, 100))
		self.assertEqual(self.call(get_account)["payment_plan"], "Pay in Full")
		self.call(save_payment_plan, "Monthly")
		account = self.call(get_account)
		self.assertEqual((account["payment_plan"], account["pay_now"]), ("Monthly", 100))
		self.assertRaises(frappe.ValidationError, self.call, save_payment_plan, "Never")

	def test_an_adult_prints_the_statement(self):
		self.register(self.make_week(300, title="Junior Week"))
		# The programs that make a PDF are not on every test server.
		with (
			patch("frappe.utils.print_utils.resolve_pdf_generator", return_value="wkhtmltopdf"),
			patch("frappe.utils.pdf.get_pdf", side_effect=lambda html, **_kwargs: html),
		):
			self.call(get_statement)
		self.addCleanup(frappe.local.response.pop, "filecontent")
		self.assertEqual(frappe.local.response.type, "pdf")
		self.assertIn("Anna Testfamily, Junior Week", frappe.local.response.filecontent)

	def test_nothing_to_pay_has_no_plan(self):
		account = self.call(get_account)
		self.assertEqual((account["balance"], account["payment_plan"], account["entries"]), (0, None, []))

	def test_the_statement_is_the_one_of_the_own_household(self):
		def print_household(*arguments, **options):
			self.assertTrue(frappe.flags.ignore_print_permissions)
			return b"%PDF"

		self.addCleanup(frappe.flags.pop, "ignore_print_permissions", None)
		with patch.object(frappe, "get_print", side_effect=print_household) as printed:
			self.call(get_statement)
		self.assertEqual(
			printed.call_args.args, ("Cmp Household", self.household.name, "Camp Family Statement")
		)
		self.assertEqual((frappe.local.response.type, frappe.local.response.filecontent), ("pdf", b"%PDF"))
		for key in ("type", "filecontent", "filename"):
			frappe.local.response.pop(key)


class TestHome(FamilyMoneyTestCase):
	def test_home_says_what_is_due_to_an_adult_only(self):
		week = self.make_week(300, 60)
		registration = self.register(week)
		line = self.call(get_home)["account"]
		self.assertEqual((line["balance"], line["asks_to_pay"]), (300, False))
		self.pay(400)
		self.assertEqual(self.call(get_home)["account"]["credit"], 100)
		self.assertIsNone(self.call(get_home, user=self.lodger)["account"])
		self.assertEqual(self.get_card(registration)["hold_expires_on"], None)

	def test_a_family_sees_what_the_camp_keeps_before_it_cancels(self):
		week = self.make_week(300, cancellation_fee=50)
		anna, ben = self.register(week), self.register(week, self.ben)
		self.assertIsNone(self.get_card(anna)["cancelling"])
		self.pay(330)
		self.assertEqual(self.get_card(anna)["cancelling"], {"kept": 50, "back": 250})
		# Only 30 was paid for Ben, so the camp keeps no more.
		self.assertEqual(self.get_card(ben)["cancelling"], {"kept": 30, "back": 0})
		self.assertEqual(self.call(get_pass, ben.name)["cancelling"], {"kept": 30, "back": 0})

	def test_the_fee_is_the_one_that_was_shown(self):
		week = self.make_week(300, cancellation_fee=50)
		anna = self.register(week)
		self.pay(300)
		shown = self.get_card(anna)["cancelling"]
		self.call(cancel_registration, anna.name, CANCEL_REASONS[0])
		self.assertEqual(self.get_money(anna, "cancellation_fee"), (shown["kept"],))
		self.assertEqual(self.get_totals(), (0, shown["back"]))


class TestPayingByCard(FamilyMoneyTestCase):
	mode = "Online"

	def get_payment(self, answer: dict) -> tuple:
		fields = ["household", "organization", "group_reservation", "amount", "status", "person"]
		return frappe.db.get_value("Cmp Payment", answer["payment"], fields)

	def test_an_adult_pays_what_is_due_or_everything(self):
		self.register(self.make_week(300, 60, deposit_amount=100), source=DESK)
		due, everything = self.call(pay, "Due"), self.call(pay, "Balance")
		home, ruth = self.household.name, self.mother.name
		self.assertEqual(self.get_payment(due), (home, None, None, 100, "Pending", ruth))
		self.assertEqual(self.get_payment(everything), (home, None, None, 300, "Pending", ruth))
		# The checkout works the amount out again.
		is_due_only = [
			frappe.db.get_value("Cmp Payment", row["payment"], "is_due_only") for row in (due, everything)
		]
		self.assertEqual(is_due_only, [1, 0])
		# A second tap pays nothing twice.
		self.assertEqual(self.call(pay, "Due"), due)

	def test_nothing_due_makes_no_payment(self):
		self.assertRaisesRegex(frappe.ValidationError, "nothing to pay", self.call, pay, "Balance")
		self.assertRaises(frappe.PermissionError, self.call, pay, "Balance", user=self.lodger)
		set_payment_mode("Pay at Camp")
		self.assertRaisesRegex(frappe.ValidationError, "no cards", self.call, pay, "Balance")

	def test_done_tells_how_the_order_stands(self):
		week = self.make_week(300, deposit_amount=100, confirmation_text="Bring a towel")
		order = self.order(make_line(self.anna, week), pay="Deposit")
		key = order["order_key"]
		placed = self.call(get_placed_order, key)
		self.assertEqual((placed["paid"], placed["still_to_pay"]), (0, 300))
		self.assertEqual(placed["payment"], {"name": order["payment"], "amount": 100})
		[held] = placed["registrations"]
		self.assertTrue(held["hold_expires_on"])
		self.assertIsNone(held["confirmation_text"])
		self.assertFalse(placed["is_on_its_way"])
		card = self.get_card(frappe._dict(name=held["name"]))
		# The account has the one button to pay.
		self.assertIsNone(card["pay_at"])
		self.assertTrue(self.call(get_home)["account"]["asks_to_pay"])
		self.assertEqual(card["hold_expires_on"], held["hold_expires_on"])

		log_charge(order["payment"], 100)
		self.assertTrue(self.call(get_placed_order, key)["is_on_its_way"])
		self.assertTrue(self.call(get_account)["is_on_its_way"])

		confirm_payment(order["payment"])
		placed = self.call(get_placed_order, key)
		self.assertEqual((placed["paid"], placed["still_to_pay"]), (100, 200))
		self.assertEqual((placed["payment"], placed["is_on_its_way"]), (None, False))
		[sure] = placed["registrations"]
		self.assertEqual((sure["status"], sure["confirmation_text"]), ("Confirmed", "Bring a towel"))

	def test_done_tells_of_places_that_are_lost(self):
		week = self.make_week(300, capacity=1)
		order = self.order(make_line(self.anna, week), pay="Full")
		self.call(cancel_checkout, order["payment"])
		placed = self.call(get_placed_order, order["order_key"])
		self.assertEqual(placed["registrations"][0]["status"], "Cancelled")
		self.assertEqual(
			(placed["still_to_pay"], placed["payment"], placed["is_refund_due"]), (0, None, False)
		)

		# The card was charged all the same, when the place was another camper's.
		other = make_person("Carl", 9)
		self.register(week, other, household=make_household("Other", {other.name: "Child"}).name)
		log_charge(order["payment"], 300)
		self.assertTrue(self.call(get_placed_order, order["order_key"])["is_on_its_way"])
		confirm_payment(order["payment"])
		placed = self.call(get_placed_order, order["order_key"])
		self.assertEqual((placed["is_on_its_way"], placed["is_refund_due"]), (False, True))

	def test_who_sees_no_account_pays_from_the_card(self):
		week = self.make_week(300)
		paul = frappe.get_doc("Cmp Person", {"user": self.lodger})
		order = self.order(make_line(paul, week), pay="Full", user=self.lodger)
		[place] = [frappe._dict(row) for row in order["registrations"]]
		card = self.get_card(place, user=self.lodger)
		self.assertEqual(card["pay_at"], f"/register/done?order={order['order_key']}")
		self.assertIsNone(self.call(get_home, user=self.lodger)["account"])
		# The hourly job cancels a payment that nobody made.
		frappe.get_doc("Cmp Payment", order["payment"]).save_by_code(status="Cancelled")
		self.assertEqual(self.get_card(place, user=self.lodger)["pay_at"], card["pay_at"])
		answer = self.call(pay_order, order["order_key"], user=self.lodger)
		self.assertEqual(self.get_payment(answer)[3:], (300, "Pending", paul.name))

	def test_an_order_is_for_who_made_it_and_the_adults_of_the_household(self):
		week = self.make_week(300)
		order = self.order(make_line(self.anna, week), pay="Full")
		paul = frappe.get_doc("Cmp Person", {"user": self.lodger})
		own = self.order(make_line(paul, week), pay="Full", user=self.lodger)
		self.assertFalse(self.call(get_placed_order, own["order_key"], user=self.lodger)["has_account"])
		self.assertTrue(self.call(get_placed_order, own["order_key"])["has_account"])
		for user in (self.lodger, self.other_leader):
			for method in (get_placed_order, pay_order):
				with self.subTest(user=user, method=method.__name__):
					self.assertRaises(
						frappe.PermissionError, self.call, method, order["order_key"], user=user
					)
		self.register(self.make_week(0, 40))
		self.assertRaises(frappe.PermissionError, self.call, get_placed_order, "")


class TestGroupPays(FamilyMoneyTestCase):
	mode = "Online"

	def setUp(self):
		super().setUp()
		self.church = make_organization()
		self.week = self.make_week(300, 60)
		values = {"organization": self.church.name, "leader": self.mother.name}
		self.group = make_group(self.week, 5, payer="Group Pays", **values)

	def join(self, name: str = "Carl"):
		return self.register(
			self.week, make_person(name, 9), household=None, group_reservation=self.group.name
		)

	def test_a_family_of_the_group_pays_nothing(self):
		code = self.group.join_code
		order = self.order(make_line(self.anna, self.week), join_code=code)
		self.assertEqual((order["payment"], order["due"]), (None, 0))
		placed = self.call(get_placed_order, order["order_key"])
		self.assertEqual(placed["registrations"][0]["sponsor"], self.church.organization_name)
		self.assertEqual((placed["paid"], placed["still_to_pay"]), (0, 0))

	def test_the_leader_sees_the_total_and_pays_it(self):
		self.join("Carl")
		self.join("Dora")
		# The same church pays for another group too, which this leader does not lead.
		other = make_group(self.week, 5, payer="Group Pays", organization=self.church.name)
		self.register(self.week, make_person("Finn", 9), household=None, group_reservation=other.name)
		[group] = self.call(get_groups)
		self.assertEqual((group["account"]["total"], group["account"]["still_to_pay"]), (600, 600))

		answer = self.call(pay_for_group, self.group.name)
		payment = frappe.get_doc("Cmp Payment", answer["payment"])
		self.assertEqual(
			(payment.organization, payment.group_reservation, payment.amount, payment.status),
			(self.church.name, self.group.name, 600, "Pending"),
		)
		payment.save_by_code(status="Paid")
		[group] = self.call(get_groups)
		account = group["account"]
		self.assertEqual((account["paid"], account["still_to_pay"], account["due_on"]), (600, 0, None))
		self.assertRaisesRegex(
			frappe.ValidationError, "nothing to pay", self.call, pay_for_group, self.group.name
		)
		self.assertFalse(any({"amount_due", "price"} & set(camper) for camper in group["campers"]))

	def test_only_the_leader_pays_and_only_where_the_group_pays(self):
		self.join()
		for user in (self.other_leader, self.lodger):
			with self.subTest(user):
				self.assertRaises(
					frappe.PermissionError, self.call, pay_for_group, self.group.name, user=user
				)
		week = self.make_week(300, 70)
		pays_itself = make_group(week, 5, leader=self.mother.name)
		self.register(week, group_reservation=pays_itself.name)
		shown = {group["name"]: group for group in self.call(get_groups)}
		self.assertNotIn("account", shown[pays_itself.name])
		self.assertRaisesRegex(
			frappe.ValidationError, "nothing to pay", self.call, pay_for_group, pays_itself.name
		)
