# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Orders when families pay: the quote, the price that the family saw, the payment, the credit, and held places."""

import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_to_date, get_datetime, getdate, now_datetime, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK, HOLD_HOURS, LATER_HOLD_DAYS
from campit.cmp_camp.sending import send_order
from campit.cmp_money.doctype.cmp_payment.cmp_payment import CmpPayment
from campit.office import register_camper
from campit.orders import get_quote, make_order, place_order
from campit.tests.money import MoneyTestCase, change_settings
from campit.tests.people import make_person, make_user
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_orders import make_key, make_line

CARE = {"item": "Before Care", "price": 20}


class PaidOrderTestCase(MoneyTestCase):
	def quote(self, *lines: dict, user: str | None = None, **cart) -> dict:
		with self.set_user(user or self.user):
			return get_quote({"lines": list(lines), **cart})

	def get_statuses(self, order: dict) -> list[str]:
		return [row["status"] for row in order["registrations"]]

	def get_payment(self, order: dict) -> CmpPayment:
		return frappe.get_doc("Cmp Payment", order["payment"])


class TestQuote(PaidOrderTestCase):
	def test_a_quote_shows_what_each_line_costs_and_stores_nothing(self):
		week = self.make_week(
			300,
			items=[CARE],
			deposit_amount=100,
			discounts=[{"kind": "Sibling", "amount": 50}, {"kind": "Code", "code": "SUMMER", "percent": 10}],
		)
		counts = [frappe.db.count(doctype) for doctype in ("Cmp Registration", "Cmp Payment")]
		lines = [make_line(self.anna, week, items={"Before Care": 2}), make_line(self.ben, week)]
		quote = self.quote(*lines, discount_code="summer")
		self.assertEqual(
			quote["lines"][0],
			{
				"attendee": self.anna.name,
				"session": week.name,
				"status": "Confirmed",
				"price": 300,
				"items": [{"item": "Before Care", "price": 20, "quantity": 2, "amount": 40}],
				"discount": 34,
				"discount_kind": "Code",
				"discount_until": None,
				"sponsor": None,
				"due": 306,
				"due_today": 100,
				"is_free": False,
			},
		)
		second = quote["lines"][1]
		self.assertEqual((second["discount_kind"], second["discount"], second["due"]), ("Sibling", 50, 250))
		self.assertEqual((quote["due"], quote["due_today"], quote["credit"]), (556, 200, 0))
		self.assertEqual((quote["mode"], quote["can_pay_deposit"]), ("Pay at Camp", False))
		self.assertEqual(quote["currency"], frappe.db.get_default("currency"))
		self.assertIsNone(quote["discount_code_error"])
		self.assertEqual(
			[frappe.db.count(doctype) for doctype in ("Cmp Registration", "Cmp Payment")], counts
		)

	def test_the_order_costs_what_the_quote_said(self):
		week = self.make_week(
			300,
			items=[CARE],
			deposit_amount=100,
			capacity=2,
			discounts=[
				{"kind": "Sibling", "percent": 15},
				{"kind": "Early Bird", "amount": 10, "valid_until": nowdate()},
			],
		)
		other = self.make_week(
			200, 40, sign_up_requires_approval=1, discounts=[{"kind": "Multi-Session", "amount": 30}]
		)
		lines = [
			make_line(self.anna, week, items={"Before Care": 1}),
			make_line(self.ben, week),
			make_line(self.mother, week),
			make_line(self.anna, other),
		]
		quote, order = self.quote(*lines), self.order(*lines)
		statuses = ["Confirmed", "Confirmed", "Waitlisted", "Pending"]
		self.assertEqual([line["status"] for line in quote["lines"]], statuses)
		self.assertEqual([line["due"] for line in quote["lines"]], [310, 255, 255, 170])
		by_camper = {(row["attendee"], row["session"]): row for row in order["registrations"]}
		for line in quote["lines"]:
			row = by_camper[line["attendee"], line["session"]]
			self.assertEqual((row["status"], row["amount_due"]), (line["status"], line["due"]))
		self.assertEqual((order["due"], order["due_today"]), (990, 200))
		self.assertEqual((quote["due"], quote["due_today"]), (990, 200))

	def test_a_wrong_code_is_an_error_beside_the_price(self):
		week = self.make_week(300)
		quote = self.quote(make_line(self.anna, week), discount_code="OLD")
		self.assertIn("does not know the code OLD", quote["discount_code_error"])
		self.assertEqual(quote["due"], 300)
		self.assertRaises(frappe.ValidationError, self.order, make_line(self.anna, week), discount_code="OLD")

	def test_a_code_counts_only_for_the_week_that_has_it(self):
		week, other = (
			self.make_week(300, discounts=[{"kind": "Code", "code": "A", "amount": 40}]),
			self.make_week(200, 40),
		)
		order = self.order(make_line(self.anna, week), make_line(self.anna, other), discount_code="a")
		self.assertEqual([row["amount_due"] for row in order["registrations"]], [260, 200])
		self.assertEqual(
			[self.get_money(row["name"], "discount_code")[0] for row in order["registrations"]], ["a", None]
		)

	def test_a_quote_counts_the_places_of_its_own_lines(self):
		week = self.make_week(300, capacity=2)
		group = make_group(week, 1, payer="Group Pays")
		lines = [make_line(self.anna, week), make_line(self.ben, week)]
		self.assertEqual(
			[line["status"] for line in self.quote(*lines)["lines"]], ["Confirmed", "Waitlisted"]
		)
		quote = self.quote(*lines, join_code=group.join_code)
		self.assertEqual([line["status"] for line in quote["lines"]], ["Confirmed", "Confirmed"])
		self.assertEqual(
			[(line["sponsor"], line["due"], line["is_free"]) for line in quote["lines"]],
			[("Hill Chapel", 0, False)] * 2,
		)

	def test_a_quote_refuses_the_people_and_weeks_that_an_order_refuses(self):
		week, hidden = self.make_week(300), self.make_week(300, 40, publish=0)
		for line in (
			make_line(make_person("Carl", 9), week),
			make_line(self.anna, hidden),
			{**make_line(self.anna, week), "session": "CSES-9999"},
			make_line(self.anna, week, selection="Counselor"),
		):
			with self.subTest(line):
				self.assertRaises(frappe.ValidationError, self.quote, line)
		self.assertRaises(
			frappe.ValidationError, self.quote, make_line(self.anna, week), user=make_user("Camp Family")
		)
		self.assertRaises(frappe.ValidationError, self.quote, make_line(self.anna, week), join_code="WRONG")

	def test_free_camp_has_no_quote(self):
		week = self.make_week(300)
		set_payment_mode("Free")
		self.assertRaises(frappe.ValidationError, self.quote, make_line(self.anna, week))


class TestPayAtCamp(PaidOrderTestCase):
	def test_everyone_with_a_place_is_confirmed_and_owes(self):
		week = self.make_week(300, 60, deposit_amount=100)
		order = self.order(make_line(self.anna, week), make_line(self.ben, week))
		self.assertEqual(self.get_statuses(order), ["Confirmed"] * 2)
		self.assertEqual((order["payment"], order["due"], order["due_today"]), (None, 600, 200))
		self.assertEqual(order["due_on"], nowdate())
		self.assertEqual({row["hold_expires_on"] for row in order["registrations"]}, {None})
		self.assertEqual(self.get_money(order["registrations"][0]["name"]), ("Confirmed", 0, "Unpaid"))
		self.assertEqual(self.get_totals(), (600, 0))

	def test_a_price_that_changed_meanwhile_is_shown_again(self):
		week = self.make_week(300)
		for due_shown in (250, None):
			errors = self.assert_refused(make_line(self.anna, week), due_shown=due_shown)
			self.assertEqual(errors, [])
		order = self.order(make_line(self.anna, week), due_shown=300.0)
		self.assertEqual(self.get_statuses(order), ["Confirmed"])

	def test_a_place_that_is_gone_changes_no_price(self):
		week = self.make_week(300, capacity=1)
		line = make_line(self.anna, week)
		due_shown = self.quote(line)["due"]
		self.register(week, make_person("Carl", 9))
		order = self.order(line, due_shown=due_shown)
		self.assertEqual(
			(self.get_statuses(order), order["due"], order["due_today"]), (["Waitlisted"], 300, 0)
		)

	def test_the_credit_of_a_family_is_used_first(self):
		self.pay(200)
		week = self.make_week(300)
		self.assertEqual(self.quote(make_line(self.anna, week))["credit"], 200)
		order = self.order(make_line(self.anna, week))
		self.assertEqual(self.get_money(order["registrations"][0]["name"]), ("Confirmed", 200, "Unpaid"))
		self.assertEqual(self.get_totals(), (100, 0))

	def test_an_other_adult_of_the_household_sees_no_credit(self):
		user = make_user("Camp Family")
		aunt = make_person("Lois", 35, user=user)
		self.household.reload().append("members", {"member": aunt.name, "household_role": "Other Adult"})
		self.household.save()
		self.pay(200)
		self.assertEqual(self.quote(make_line(aunt, self.make_week(300)), user=user)["credit"], 0)

	def test_an_adult_without_a_household_gets_one(self):
		user = make_user("Camp Family")
		adult = make_person("Lois", 35, user=user)
		week = self.make_week(300)
		self.assertEqual(self.quote(make_line(adult, week), user=user)["due"], 300)
		self.assertIsNone(adult.reload().family)
		order = self.order(make_line(adult, week), user=user)
		household = adult.reload().family
		self.assertTrue(household)
		self.assertEqual(self.get_money(order["registrations"][0]["name"], "household"), (household,))

	def test_a_group_that_pays_owes_for_its_campers(self):
		week = self.make_week(300)
		group = make_group(week, 3, payer="Group Pays")
		order = self.order(make_line(self.anna, week), join_code=group.join_code)
		self.assertEqual((order["due"], order["payment"], order["due_on"]), (0, None, None))
		church = frappe.get_doc("Cmp Organization", group.organization)
		self.assertEqual((self.get_totals(), self.get_totals(church)), ((0, 0), (300, 0)))
		self.assertEqual(self.get_money(order["registrations"][0]["name"])[2], "Unpaid")

	def test_the_office_registers_without_a_price_that_it_saw(self):
		week = self.make_week(300)
		name = register_camper(week.name, self.anna.name, make_key(), selection="Camper")
		self.assertEqual(self.get_money(name), ("Confirmed", 0, "Unpaid"))
		alone = make_person("Lois", 35)
		with self.assertRaises(frappe.ValidationError) as refusal:
			register_camper(week.name, alone.name, make_key(), selection="Camper")
		self.assertIn("in no household", str(refusal.exception))

	def test_a_cart_with_impossible_money_is_refused(self):
		line = make_line(self.anna, self.make_week(300))
		for money in (
			{"due_shown": "300"},
			{"due_shown": -1},
			{"due_shown": float("inf")},
			{"due_shown": 10**400},
			{"discount_code": ["!=", ""]},
			{"pay": 5},
			{"aid": "yes"},
			{"aid": {"amount": None}},
			{"aid": {"amount": float("nan")}},
			{"aid": {"amount": 5, "reason": {}}},
		):
			with (
				self.subTest(money),
				self.set_user(self.user),
				self.assertRaises(frappe.ValidationError) as refusal,
			):
				place_order(json.dumps({"lines": [line], "due_shown": 300, **money}), make_key())
			self.assertIn("cannot be read", str(refusal.exception))


class TestOnline(PaidOrderTestCase):
	mode = "Online"

	def assert_held(self, registration, **time):
		"""The place waits for a payment for *time* from now, such as hours=1."""
		status, until = self.get_money(registration, "status", "hold_expires_on")
		self.assertEqual(status, "Pending")
		left = get_datetime(until) - now_datetime()
		self.assertLess(abs(left - timedelta(**time)), timedelta(minutes=2))

	def test_a_place_is_held_for_an_hour_until_the_family_pays(self):
		week = self.make_week(300, deposit_amount=100)
		lines, key = [make_line(self.anna, week), make_line(self.ben, week)], make_key()
		self.assertTrue(self.quote(*lines)["can_pay_deposit"])
		order = self.order(*lines, key=key, pay="Deposit")
		names = [row["name"] for row in order["registrations"]]
		for name in names:
			self.assert_held(name, hours=HOLD_HOURS)
		self.assertTrue(order["registrations"][0]["hold_expires_on"])
		self.assertEqual((order["due"], order["due_today"], order["due_on"]), (600, 200, nowdate()))

		payment = self.get_payment(order)
		self.assertEqual((payment.amount, payment.status, payment.payment_method), (200, "Pending", "Online"))
		self.assertEqual((payment.household, payment.person), (self.household.name, self.mother.name))
		self.assertEqual((payment.order_key, payment.received_on), (key, None))
		# The same order again finds the same payment.
		self.assertEqual(self.order(*lines, key=key, pay="Deposit"), order)

		payment.save_by_code(status="Paid")
		self.assertEqual([self.get_money(name) for name in names], [("Confirmed", 100, "Unpaid")] * 2)
		self.assertIsNone(self.order(*lines, key=key, pay="Deposit")["payment"])

	def test_a_family_pays_everything_at_once(self):
		week = self.make_week(300, deposit_amount=100)
		waiting = self.make_week(200, 40, sign_up_requires_approval=1)
		order = self.order(make_line(self.anna, week), make_line(self.anna, waiting), pay="Full")
		self.assertEqual((order["due"], order["due_today"]), (500, 100))
		# Nobody pays for a camp week that still has to say yes.
		self.assertEqual(self.get_payment(order).amount, 300)

	def test_the_credit_comes_off_the_payment(self):
		self.pay(200)
		week = self.make_week(180)
		order = self.order(make_line(self.anna, week), make_line(self.ben, week), pay="Full")
		self.assertEqual((order["due"], self.get_payment(order).amount), (360, 160))
		# 180 of the 200 are enough for the first one.
		self.assertEqual(self.get_statuses(order), ["Confirmed", "Pending"])
		self.get_payment(order).save_by_code(status="Paid")
		self.assertEqual(self.get_totals(), (0, 0))

	def test_a_credit_that_is_enough_needs_no_payment(self):
		self.pay(500)
		order = self.order(make_line(self.anna, self.make_week(300)), pay="Full")
		self.assertEqual((order["payment"], self.get_statuses(order)), (None, ["Confirmed"]))
		self.assertEqual(self.get_totals(), (0, 200))

	def test_a_free_camp_week_waits_for_no_payment(self):
		order = self.order(make_line(self.anna, self.make_week(0)))
		self.assertEqual((order["payment"], self.get_statuses(order)), (None, ["Confirmed"]))

	def test_the_office_waits_for_no_payment(self):
		week = self.make_week(300, capacity=2)
		name = register_camper(week.name, self.anna.name, make_key(), selection="Camper")
		self.assertEqual(self.get_money(name), ("Confirmed", 0, "Unpaid"))
		self.register(week, make_person("Carl", 9))
		name = register_camper(
			week.name, self.ben.name, make_key(), selection="Camper", override_reason="The director said yes"
		)
		self.assertEqual(self.get_money(name)[0], "Confirmed")

	def test_who_gets_a_place_later_has_two_days_to_pay(self):
		week = self.make_week(300, capacity=1)
		first = self.register(week, make_person("Carl", 9), source=DESK)
		waiting = self.register(week)
		pending = self.register(self.make_week(200, 40, sign_up_requires_approval=1), self.ben)
		first.reload().cancel("Sick")
		self.assert_held(waiting, days=LATER_HOLD_DAYS)
		pending.reload().approve()
		self.assert_held(pending, days=LATER_HOLD_DAYS)
		waiting.reload().cancel("Too late")
		waiting.reinstate()
		self.assert_held(waiting, days=LATER_HOLD_DAYS)

	def test_a_later_hold_ends_when_camp_begins(self):
		week = self.make_week(300, 1, sign_up_requires_approval=1)
		pending = self.register(week)
		pending.approve()
		status, until = self.get_money(pending, "status", "hold_expires_on")
		self.assertEqual((status, until), ("Pending", get_datetime(week.start_date)))
		closes = add_to_date(now_datetime(), days=1)
		begun = self.make_week(300, 0, sign_up_requires_approval=1, sign_ups_close_on=closes)
		late = self.register(begun, self.ben)
		late.approve()
		self.assertEqual(self.get_money(late), ("Confirmed", 0, "Unpaid"))

	def test_a_move_holds_nobody_who_was_confirmed(self):
		week, dearer = self.make_week(300, deposit_amount=100), self.make_week(500, 40, deposit_amount=400)
		registration = self.register(week)
		self.pay(100)
		registration.reload().move(dearer.name)
		self.assertEqual(self.get_money(registration), ("Confirmed", 100, "Unpaid"))
		self.assertEqual(self.get_money(registration, "amount_due"), (500,))
		held = self.register(self.make_week(300, 50), self.ben)
		held.move(dearer.name)
		self.assert_held(held, days=LATER_HOLD_DAYS)

	def test_a_credit_confirms_who_comes_from_the_waitlist_with_one_email(self):
		week = self.make_week(300, capacity=1)
		first, waiting = self.register(week, make_person("Carl", 9), source=DESK), self.register(week)
		self.pay(700)
		self.enqueue.reset_mock()
		first.reload().cancel("Sick")
		self.assertEqual(self.get_money(waiting), ("Confirmed", 300, "Paid"))
		calls = [
			call for call in self.enqueue.call_args_list if call.kwargs.get("registration") == waiting.name
		]
		self.assertEqual([call.kwargs["kind"] for call in calls], ["Promoted"])

	def test_without_a_gateway_nobody_waits_and_camp_finance_hears_of_it(self):
		change_settings(payment_gateway=None)
		week = self.make_week(300)
		self.assertEqual(self.quote(make_line(self.anna, week))["mode"], "Pay at Camp")
		self.enqueue.reset_mock()
		order = self.order(make_line(self.anna, week), pay="Full")
		self.assertEqual((order["payment"], self.get_statuses(order)), (None, ["Confirmed"]))
		notices = [call.kwargs["doc"].title for call in self.enqueue.call_args_list if "doc" in call.kwargs]
		self.assertEqual(len(notices), 1)
		self.assertIn("Payment Gateway", notices[0])


class TestHelpWithTheCost(PaidOrderTestCase):
	mode = "Online"

	def test_an_order_that_asks_for_help_waits_and_is_not_charged(self):
		week, free = self.make_week(300), self.make_week(0, 40)
		lines = [make_line(self.anna, week), make_line(self.ben, week), make_line(self.anna, free)]
		order = self.order(*lines, pay="Full", aid={"amount": 400, "reason": "I lost my job"})
		names = [row["name"] for row in order["registrations"]]
		self.assertEqual((order["payment"], order["due"], order["due_today"]), (None, 600, 0))
		# Nobody has to say yes to what costs nothing.
		self.assertEqual(self.get_statuses(order), ["Pending", "Pending", "Confirmed"])
		fields = ("aid_requested", "aid_amount_requested", "hold_expires_on")
		self.assertEqual(self.get_money(names[0], *fields), (1, 300, None))
		self.assertEqual(self.get_money(names[1], *fields), (1, 100, None))
		self.assertEqual(self.get_money(names[0], "aid_reason"), ("I lost my job",))
		self.assertEqual(self.get_totals(), (0, 0))

	def test_an_approval_does_not_answer_the_request(self):
		week = self.make_week(300, sign_up_requires_approval=1)
		order = self.order(make_line(self.anna, week), aid={"amount": 100, "reason": None})
		registration = frappe.get_doc("Cmp Registration", order["registrations"][0]["name"])
		self.enqueue.reset_mock()
		registration.approve()
		self.assertEqual(self.get_money(registration, "status", "hold_expires_on"), ("Pending", None))
		self.assertTrue(registration.approved_by)
		self.enqueue.assert_not_called()

		# As `award_aid` does it.
		answer = {"aid_amount": 300, "aid_answered_on": now_datetime()}
		registration.save_standing(week, registration.get_taken(week), **answer)
		self.assertEqual(self.get_money(registration, "status", "amount_due"), ("Confirmed", 0))


class TestEmails(PaidOrderTestCase):
	mode = "Online"

	@contextmanager
	def catch_emails(self):
		with patch("campit.cmp_camp.sending.send_email") as send:
			yield send

	def test_a_held_place_is_in_no_confirmation(self):
		week, free = self.make_week(300), self.make_week(0, 40, title="Free Week")
		order = self.order(make_line(self.anna, week), make_line(self.anna, free), pay="Full")
		held, confirmed = [row["name"] for row in order["registrations"]]
		with self.catch_emails() as send:
			send_order(order["order_key"])
		self.assertEqual(send.call_args.args[3], [("Cmp Registration", confirmed)])

		self.get_payment(order).save_by_code(status="Paid")
		with self.catch_emails() as send:
			send_order(order["order_key"])
		self.assertEqual({name for _doctype, name in send.call_args.args[3]}, {held, confirmed})

	def test_an_order_of_held_places_sends_nothing(self):
		order = self.order(make_line(self.anna, self.make_week(300)), pay="Full")
		with self.catch_emails() as send:
			send_order(order["order_key"])
		send.assert_not_called()
