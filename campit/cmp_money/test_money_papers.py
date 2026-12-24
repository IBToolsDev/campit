# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The statements, the money reports and the number cards: their totals, and who may see them."""

import frappe
from frappe.desk.query_report import run as run_as_screen
from frappe.utils import add_months, getdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_money.account import get_entries
from campit.cmp_money.amounts import round_money
from campit.cmp_money.numbers import get_month_card, get_open_card, get_refunds_card
from campit.cmp_money.statements import get_camp_statement
from campit.setup.sample_data import create_sample_data, delete_all_data
from campit.tests.money import MoneyTestCase, change_settings, refund
from campit.tests.people import make_user
from campit.tests.test_navigation import set_payment_mode

REPORTS = (
	"Camp Household Account",
	"Camp Payments by Day",
	"Camp Balances Due",
	"Camp Revenue by Session",
	"Camp Ledger Export",
	"Camp Camperships",
)


def run(report: str, **filters) -> list[dict]:
	return frappe.get_doc("Report", report).execute_script_report(filters=filters)[1]


class TestStatements(MoneyTestCase):
	def test_the_statement_total_is_the_balance_of_the_account(self):
		self.register(self.make_week(300))
		self.pay(100)
		statement = get_camp_statement("Cmp Household", self.household.name)
		self.assertEqual([row["kind"] for row in statement["entries"]], ["Charge", "Payment"])
		self.assertEqual(statement["balance"], statement["entries"][-1]["balance"])
		self.assertIn("200.00", statement["balance"])

	def test_the_print_format_shows_the_statement(self):
		self.register(self.make_week(300, title="Junior Week"))
		page = frappe.get_print("Cmp Household", self.household.name, "Camp Family Statement")
		self.assertIn("Junior Week", page)
		self.assertIn("300.00", page)
		organization = make_organization()
		page = frappe.get_print("Cmp Organization", organization.name, "Camp Organization Statement")
		self.assertIn("Statement for", page)

	def test_the_family_sees_its_own_statement_and_others_do_not(self):
		with self.set_user(self.user):
			get_camp_statement("Cmp Household", self.household.name)
		for profile in ("Camp Family", "Camp Nurse"):
			with self.set_user(make_user(profile)):
				self.assertRaises(
					frappe.PermissionError, get_camp_statement, "Cmp Household", self.household.name
				)

		# It names children of other families, and the leader of a group is not their guardian.
		group = make_group(self.make_week(300), leader=self.mother.name)
		with self.set_user(self.user):
			self.assertRaises(
				frappe.PermissionError, get_camp_statement, "Cmp Organization", group.organization
			)
		set_payment_mode("Free")
		self.assertRaises(frappe.ValidationError, get_camp_statement, "Cmp Household", self.household.name)


class TestReports(MoneyTestCase):
	def setUp(self):
		super().setUp()
		# Only the money of this test.
		frappe.db.delete("Cmp Payment")
		frappe.db.delete("Cmp Registration")
		change_settings(gl_code_registration="4000")
		self.week = self.make_week(300, title="Junior Week", gl_code="4100")
		self.registration = self.register(self.week)
		self.other = self.register(self.make_week(200, 40), self.ben)

	def test_the_ledger_balances_to_the_payments(self):
		self.pay(350)
		payment = self.pay(200)
		refund(payment, 80)

		rows = run("Camp Ledger Export")
		kept = sum(row["credit"] - row["debit"] for row in rows)
		self.assertEqual(kept, 350 + 200 - 80)
		self.assertEqual(sum(row["debit"] for row in rows), 80)
		by_code = {}
		for row in rows:
			by_code[row["gl_code"]] = by_code.get(row["gl_code"], 0) + row["credit"] - row["debit"]
		# 300 of the first week, the rest of the second week. 30 are nobody's yet.
		self.assertEqual(by_code, {"4100": 300, "4000": 170})

	def test_the_ledger_of_the_sample_camp_balances_to_its_payments(self):
		delete_all_data()
		create_sample_data()
		payments = frappe.get_all("Cmp Payment", fields=["amount", "refund_amount"])
		self.assertTrue(payments)
		rows = run("Camp Ledger Export")
		self.assertEqual(
			round_money(sum(row["credit"] - row["debit"] for row in rows)),
			round_money(sum(row.amount - row.refund_amount for row in payments)),
		)

	def test_each_report_adds_up(self):
		self.pay(350)
		self.assertEqual([row["balance"] for row in run("Camp Household Account")], [150])
		entries = run("Camp Household Account", household=self.household.name)
		self.assertEqual(entries[-1]["balance"], 150)
		[day] = run("Camp Payments by Day")
		self.assertEqual((day["count"], day["net"]), (1, 350))
		[due] = run("Camp Balances Due")
		self.assertEqual((due["balance"], due["account"]), (150, self.household.name))
		revenue = run("Camp Revenue by Session", session=self.week.name)
		self.assertEqual([(row["expected"], row["paid"], row["open"]) for row in revenue], [(300, 300, 0)])
		self.assertEqual(run("Camp Camperships"), [])
		self.registration.db_set({"aid_requested": 1, "aid_amount_requested": 100})
		self.assertEqual([row["aid_amount_requested"] for row in run("Camp Camperships")], [100])

	def test_each_refund_keeps_its_own_day(self):
		"""A second refund changes nothing in a month that the books have closed."""
		today = getdate()
		last_month, before_that = add_months(today, -1), add_months(today, -2)
		payment = self.pay(300, received_on=before_that)
		closed = {"from_date": before_that, "to_date": last_month}
		refund(payment, 100, last_month)
		books = [run(report, **closed) for report in ("Camp Payments by Day", "Camp Ledger Export")]
		self.assertEqual(get_month_card()["value"], 0)

		refund(payment.reload(), 40, today)
		self.assertEqual(
			[run(report, **closed) for report in ("Camp Payments by Day", "Camp Ledger Export")], books
		)
		self.assertEqual(sum(row["debit"] for row in run("Camp Ledger Export")), 140)
		self.assertEqual(get_month_card()["value"], -40)
		entries = get_entries("Cmp Household", self.household.name)
		self.assertEqual(
			[(entry.date, entry.amount) for entry in entries if entry.kind == "Refund"],
			[(last_month, 100), (today, 40)],
		)

	def test_the_cards_count_money(self):
		self.pay(550)
		self.assertEqual(get_month_card()["value"], 550)
		self.assertEqual(get_open_card()["value"], 0)
		self.registration.cancel("Sick")
		self.assertEqual(get_refunds_card()["value"], 350)

	def test_the_treasurer_runs_every_report_without_a_filter(self):
		self.pay(350)
		with self.set_user(make_user("Camp Treasurer")):
			for report in REPORTS:
				with self.subTest(report=report):
					self.assertTrue(run_as_screen(report)["columns"])

	def test_every_report_and_card_refuses_in_a_free_camp_and_without_the_role(self):
		with self.set_user(make_user("Camp Nurse")):
			self.assertRaises(frappe.PermissionError, get_open_card)
		set_payment_mode("Free")
		for report in REPORTS:
			self.assertRaises(frappe.ValidationError, run, report)
		for card in (get_month_card, get_open_card, get_refunds_card):
			self.assertRaises(frappe.ValidationError, card)
