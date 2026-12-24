# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Paying by card: the way to the gateway, what its charges confirm, and what Camp Finance puts right by hand.

A stand-in takes the place of the gateway, and a test writes down what it charged.
"""

import json
from unittest.mock import patch
from urllib.parse import parse_qsl, urlparse

import frappe
from frappe.utils import add_days, add_to_date, get_datetime, now_datetime
from payments.templates.pages import stripe_checkout

from campit import checkout
from campit.checkout import (
	cancel_checkout,
	confirm_payment,
	make_payment,
	reconcile_payments,
	start_checkout,
)
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import (
	DESK,
	GAVE_UP,
	HOLD_HOURS,
	HOLD_OVER,
)
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import make_session
from campit.cmp_camp.sending import send_change
from campit.cmp_money.account import HOUSEHOLD, ORGANIZATION
from campit.cmp_money.doctype.cmp_payment.cmp_payment import CmpPayment
from campit.home import cancel_registration
from campit.payment_mode import get_card_problem, get_test_gateways
from campit.tests.money import GATEWAY, change_settings
from campit.tests.payment_gateway import CHECKOUT_URL, mock_gateway
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_orders import make_line
from campit.tests.test_paid_orders import PaidOrderTestCase


def log_charge(payment: CmpPayment | str, amount: float, currency: str | None = None, **values) -> str:
	"""What the gateway keeps after it charged *amount* for *payment*."""
	payment = frappe.get_doc("Cmp Payment", payment) if isinstance(payment, str) else payment
	request = {
		"doctype": "Integration Request",
		"integration_request_service": GATEWAY,
		"reference_doctype": payment.doctype,
		"reference_docname": payment.name,
		"status": "Completed",
		# As the address of the checkout gives it.
		"data": json.dumps({"amount": str(amount), "currency": currency or payment.currency}),
		**values,
	}
	return frappe.get_doc(request).insert(ignore_permissions=True).name


class CheckoutTestCase(PaidOrderTestCase):
	mode = "Online"

	def setUp(self):
		super().setUp()
		self.commit = self.enterContext(patch.object(frappe.db, "commit"))
		self.gateway = self.enterContext(mock_gateway())
		self.week = self.make_week(300, title="Junior Week", capacity=2, deposit_amount=100)

	def order_both(self, pay: str = "Full") -> tuple[CmpPayment, list[str]]:
		"""The waiting payment of an order for Anna and Ben, and their registrations."""
		order = self.order(make_line(self.anna, self.week), make_line(self.ben, self.week), pay=pay)
		return self.get_payment(order), [row["name"] for row in order["registrations"]]

	def start(self, payment: CmpPayment | str, user: str | None = None) -> str:
		with self.set_user(user or self.user):
			return start_checkout(getattr(payment, "name", payment))["url"]

	def give_up(self, payment: CmpPayment, user: str | None = None) -> None:
		with self.set_user(user or self.user):
			cancel_checkout(payment.name)

	def get_asked(self) -> dict:
		"""What the gateway was asked for last."""
		return self.gateway.get_payment_url.call_args.kwargs

	def let_time_run_out(self, *names: str, is_swept: bool = True) -> None:
		"""End the time to pay for *names*. With *is_swept* the job that runs every 5 minutes was there too."""
		over = add_to_date(now_datetime(), minutes=-1)
		for name in names:
			frappe.db.set_value("Cmp Registration", name, "hold_expires_on", over)
			if is_swept:
				frappe.get_doc("Cmp Registration", name).release_expired_hold()

	def register_carl(self, **values):
		"""Someone of another family in the camp week."""
		carl = make_person("Carl", 9)
		other = make_household("Other", {carl.name: "Child"})
		return self.register(self.week, carl, household=other.name, **values)

	def get_queued(self) -> list[tuple[str, str]]:
		"""(registration, kind) of each email about a change, and (order, "Order") of each about an order."""
		calls = [call.kwargs for call in self.enqueue.call_args_list]
		return [
			(call.get("registration") or call["order_key"], call.get("kind", "Order"))
			for call in calls
			if "registration" in call or "order_key" in call
		]

	def get_notices(self) -> list[str]:
		"""What Camp Finance heard since the last look."""
		notices = [call.kwargs["doc"].title for call in self.enqueue.call_args_list if "doc" in call.kwargs]
		self.enqueue.reset_mock()
		return notices


class TestStartCheckout(CheckoutTestCase):
	def test_one_checkout_pays_for_two_children_in_two_camp_weeks(self):
		later = self.make_week(200, 40)
		order = self.order(
			*(make_line(child, week) for week in (self.week, later) for child in (self.anna, self.ben)),
			pay="Full",
		)
		self.assertEqual(self.get_statuses(order), ["Pending"] * 4)
		filters = {"household": self.household.name}
		self.assertEqual(frappe.get_all("Cmp Payment", filters=filters, pluck="name"), [order["payment"]])

		self.assertEqual(self.start(order["payment"]), CHECKOUT_URL)
		asked = self.get_asked()
		self.assertEqual((asked["amount"], asked["currency"]), (1000, self.get_payment(order).currency))
		self.assertEqual(
			(asked["reference_doctype"], asked["reference_docname"], asked["payment_gateway"]),
			("Cmp Payment", order["payment"], GATEWAY),
		)
		self.assertEqual(asked["redirect_to"], f"/camp/register/done?order={order['order_key']}")
		self.assertNotIn("Anna", str(asked))
		# A second tap opens the same page.
		self.start(order["payment"])
		self.assertEqual(self.get_asked(), asked)

	def test_the_locks_end_before_the_gateway_is_asked(self):
		payment, _names = self.order_both()
		self.gateway.get_payment_url.side_effect = lambda **_asked: self.commit.assert_called_once()
		self.start(payment)
		self.gateway.get_payment_url.assert_called_once()

	def test_the_places_stay_held_for_another_hour(self):
		payment, names = self.order_both()
		soon = add_to_date(now_datetime(), minutes=5)
		late = add_to_date(now_datetime(), days=2)
		for name, hold in zip(names, (soon, late), strict=True):
			frappe.db.set_value("Cmp Registration", name, "hold_expires_on", hold)
		self.start(payment)
		first, second = (self.get_money(name, "hold_expires_on")[0] for name in names)
		self.assertGreater(first, add_to_date(now_datetime(), minutes=58))
		self.assertEqual(second.replace(microsecond=0), late.replace(microsecond=0))

	def test_another_amount_makes_another_payment(self):
		payment, names = self.order_both()
		with self.set_user(self.user):
			cancel_registration(names[1], "Sick or hurt")
		self.start(payment)
		self.assertEqual(self.get_asked()["amount"], 300)
		new = self.get_asked()["reference_docname"]
		self.assertNotEqual(new, payment.name)
		self.assertEqual(payment.reload().status, "Cancelled")
		self.assertEqual(frappe.db.get_value("Cmp Payment", new, "order_key"), payment.order_key)
		with self.assertRaisesRegex(frappe.ValidationError, "load the page again"):
			self.start(payment)

		# The office got a check.
		self.pay(120)
		self.start(new)
		self.assertEqual(self.get_asked()["amount"], 180)

	def test_who_chose_the_deposit_pays_only_deposits(self):
		payment, names = self.order_both(pay="Deposit")
		self.assertEqual(payment.amount, 200)
		with self.set_user(self.user):
			cancel_registration(names[1], "Sick or hurt")
		self.start(payment)
		self.assertEqual(self.get_asked()["amount"], 100)

	def test_nothing_to_pay_or_no_place_opens_no_checkout(self):
		payment, names = self.order_both()
		self.let_time_run_out(*names, is_swept=False)
		with self.assertRaisesRegex(frappe.ValidationError, "time to pay ran out"):
			self.start(payment)
		self.let_time_run_out(*names)
		with self.assertRaisesRegex(frappe.ValidationError, "nothing to pay"):
			self.start(payment)
		self.gateway.get_payment_url.assert_not_called()

	def test_only_the_family_opens_it(self):
		payment, _names = self.order_both()
		grandmother = make_user("Camp Family")
		lois = make_person("Lois", 70, user=grandmother)
		self.household.append("members", {"member": lois.name, "household_role": "Other Adult"})
		father = make_user("Camp Family")
		paul = make_person("Paul", 41, user=father)
		self.household.append("members", {"member": paul.name, "household_role": "Adult"})
		self.household.save()
		stranger = make_user("Camp Family")
		make_household("Other", {make_person("Peter", 40, user=stranger).name: "Adult"})

		self.assertEqual(self.start(payment, user=father), CHECKOUT_URL)
		for user in (stranger, grandmother, make_user("Camp Family")):
			for name in (payment.name, "CPAY-999999"):
				for method in (start_checkout, cancel_checkout):
					with self.subTest((user, name, method.__name__)), self.set_user(user):
						with self.assertRaisesRegex(frappe.PermissionError, "There is no such payment"):
							method(name)
		# Whoever ordered can pay too.
		payment.db_set("person", lois.name)
		self.assertEqual(self.start(payment, user=grandmother), CHECKOUT_URL)

	def test_no_card_is_charged_on_a_demo_site_or_in_another_mode(self):
		payment, _names = self.order_both()
		with patch("campit.checkout.is_demo_site", return_value=True):
			self.assertRaisesRegex(frappe.ValidationError, "No card is charged", self.start, payment)
		change_settings(payment_mode="Pay at Camp")
		self.assertRaisesRegex(frappe.ValidationError, "call the camp", self.start, payment)
		self.gateway.get_payment_url.assert_not_called()

	def test_a_gateway_that_does_not_answer_is_no_riddle(self):
		payment, _names = self.order_both()
		self.gateway.get_payment_url.side_effect = ConnectionError("no route to 10.0.0.1")
		with self.assertRaises(frappe.ValidationError) as refusal:
			self.start(payment)
		self.assertIn("nothing was charged", str(refusal.exception))
		self.assertNotIn("10.0.0.1", str(refusal.exception))
		self.assertEqual(payment.reload().status, "Pending")

	def test_a_card_that_was_charged_is_not_charged_again(self):
		payment, names = self.order_both()
		page = f"/camp/register/done?order={payment.order_key}"
		log_charge(payment, 600)
		self.assertEqual(self.start(payment), page)
		self.assertEqual(self.get_money(names[0]), ("Confirmed", 300, "Paid"))
		self.assertEqual(self.start(payment), page)
		self.gateway.get_payment_url.assert_not_called()

	def test_an_account_is_paid_without_an_order(self):
		self.register(self.week)
		account = (HOUSEHOLD, self.household.name)
		for is_due_only, amount in ((True, 100), (False, 300)):
			with self.subTest(is_due_only=is_due_only):
				payment = make_payment(account, 1, self.mother.name, is_due_only=is_due_only)
				self.start(payment)
				self.assertEqual(self.get_asked()["amount"], amount)
				self.assertEqual(self.get_asked()["redirect_to"], "/camp/account")

	def test_the_leader_pays_for_the_group(self):
		leader = make_user("Camp Family")
		person = make_person("Phoebe", 40, user=leader)
		group = make_group(self.week, 2, payer="Group Pays", leader=person.name)
		registration = self.register(self.week, group_reservation=group.name)
		payment = make_payment(
			(ORGANIZATION, group.organization), 1, person.name, group_reservation=group.name
		)
		self.start(payment, user=leader)
		asked = self.get_asked()
		self.assertEqual((asked["amount"], asked["redirect_to"]), (300, f"/camp/group/{group.name}"))
		self.assertRaises(frappe.PermissionError, self.start, asked["reference_docname"])
		log_charge(asked["reference_docname"], 300)
		confirm_payment(asked["reference_docname"])
		self.assertEqual(self.get_money(registration, "sponsor_paid", "payment_status"), (300, "Paid"))


class TestGivingUp(CheckoutTestCase):
	def test_the_places_go_to_the_waitlist_at_once(self):
		payment, names = self.order_both()
		waiting = self.register_carl()
		self.assertEqual(waiting.status, "Waitlisted")
		self.enqueue.reset_mock()
		self.give_up(payment)
		self.assertEqual(payment.reload().status, "Cancelled")
		self.assertEqual(self.get_money(names[0], "status", "cancel_reason"), ("Cancelled", GAVE_UP))
		self.assertEqual(waiting.reload().status, "Pending")
		# The family did this just now, so only the other one hears.
		self.assertEqual(self.get_queued(), [(waiting.name, "Promoted")])
		self.assertEqual(self.get_totals(), (0, 0))

		self.enqueue.reset_mock()
		self.give_up(payment)
		self.enqueue.assert_not_called()

	def test_a_place_with_days_to_pay_stays(self):
		payment, names = self.order_both()
		later = add_to_date(now_datetime(), days=2)
		frappe.db.set_value("Cmp Registration", names[1], "hold_expires_on", later)
		self.give_up(payment)
		self.assertEqual([self.get_money(name)[0] for name in names], ["Cancelled", "Pending"])

	def test_who_paid_meanwhile_keeps_the_place(self):
		payment, names = self.order_both()
		log_charge(payment, 600)
		self.give_up(payment)
		self.assertEqual([self.get_money(name)[0] for name in names], ["Confirmed"] * 2)


class TestCharges(CheckoutTestCase):
	def test_a_charge_confirms_the_order_once(self):
		payment, names = self.order_both()
		charge = log_charge(payment, 600)
		self.enqueue.reset_mock()
		for _call in range(2):
			with self.set_user("Guest"):
				page = payment.run_method("on_payment_authorized", "Completed")
			self.assertEqual(page, f"/camp/register/done?order={payment.order_key}")
		payment.reload()
		self.assertEqual(
			(payment.status, payment.integration_request, payment.problem), ("Paid", charge, None)
		)
		self.assertEqual([self.get_money(name) for name in names], [("Confirmed", 300, "Paid")] * 2)
		self.assertEqual(self.get_queued(), [(payment.order_key, "Order")])
		self.assertEqual(self.get_notices(), [])

	def test_without_a_charge_the_callback_confirms_nothing(self):
		payment, names = self.order_both()
		log_charge(payment, 600, status="Queued")
		log_charge(make_payment(payment.account, 600, self.mother.name), 600)
		payment.on_payment_authorized("Completed")
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Pending", "Pending"))

	def test_a_wrong_charge_is_reported_once_and_books_nothing(self):
		payment, names = self.order_both()
		wrong = [
			{"amount": 5},
			{"amount": 600, "currency": "XXX"},
			{"amount": 600, "integration_request_service": "Other Cards"},
			{"amount": "nan"},
		]
		for values in wrong:
			with self.subTest(values):
				self.enqueue.reset_mock()
				charge = log_charge(payment, **values)
				payment.on_payment_authorized("Completed")
				reconcile_payments()
				[notice] = self.get_notices()
				self.assertIn("Testfamily", notice)
				self.assertIn(charge, payment.reload().problem)
				self.assertEqual((payment.status, self.get_money(names[0])[0]), ("Pending", "Pending"))

		# A small charge that came first or last does not hide the right one.
		log_charge(payment, 600)
		log_charge(payment, 5)
		payment.on_payment_authorized("Completed")
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Paid", "Confirmed"))

	def test_a_charge_for_a_check_is_reported(self):
		self.enqueue.reset_mock()
		payment = self.pay(20)
		charge = log_charge(payment, 20)
		reconcile_payments()
		reconcile_payments()
		[notice] = self.get_notices()
		self.assertIn("did not ask for it", notice)
		self.assertIn(charge, payment.reload().problem)
		self.assertEqual((payment.status, payment.integration_request), ("Paid", None))

	def test_a_second_charge_is_reported_and_counts_once(self):
		payment, _names = self.order_both()
		log_charge(payment, 600)
		payment.on_payment_authorized("Completed")
		self.enqueue.reset_mock()
		second = log_charge(payment, 600)
		payment.on_payment_authorized("Completed")
		payment.on_payment_authorized("Completed")
		[notice] = self.get_notices()
		self.assertIn("second time", notice)
		self.assertIn(second, payment.reload().problem)
		self.assertEqual(self.get_totals(), (0, 0))

	def test_a_place_whose_time_ran_out_comes_back(self):
		for is_swept in (True, False):
			with self.subTest(is_swept=is_swept):
				self.week = self.make_week(300, 40 if is_swept else 50, capacity=2)
				payment, names = self.order_both()
				self.let_time_run_out(*names, is_swept=is_swept)
				log_charge(payment, 600)
				self.enqueue.reset_mock()
				payment.on_payment_authorized("Completed")
				self.assertEqual([self.get_money(name) for name in names], [("Confirmed", 300, "Paid")] * 2)
				self.assertEqual(self.get_money(names[0], "cancel_reason", "cancelled_on"), (None, None))
				self.assertEqual(self.get_queued(), [(payment.order_key, "Order")])
				self.assertEqual(self.get_notices(), [])

	def test_money_for_a_place_that_is_gone_is_reported(self):
		payment, names = self.order_both()
		self.let_time_run_out(*names)
		self.register_carl(source=DESK)
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		payment.on_payment_authorized("Completed")
		self.assertEqual(self.get_money(names[0]), ("Confirmed", 300, "Paid"))
		self.assertEqual(self.get_money(names[1]), ("Cancelled", 0, "Refund Due"))
		self.assertIn((names[1], "Paid Too Late"), self.get_queued())
		[notice] = self.get_notices()
		self.assertIn("Ben Testfamily, Junior Week", notice)
		self.assertEqual((payment.reload().status, self.get_totals()), ("Paid", (0, 300)))

		with patch("campit.cmp_camp.sending.send_email") as send:
			send_change(names[1], "Paid Too Late")
		self.assertIn("no free place any more", send.call_args.args[2])

	def test_a_charge_after_the_family_gave_up_counts(self):
		payment, names = self.order_both()
		self.give_up(payment)
		log_charge(payment, 600)
		payment.on_payment_authorized("Completed")
		self.assertEqual([self.get_money(name)[0] for name in names], ["Confirmed"] * 2)

	def test_the_money_goes_to_the_new_registration_of_who_gave_up(self):
		payment, names = self.order_both()
		self.give_up(payment)
		again, new_names = self.order_both()
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		payment.on_payment_authorized("Completed")
		self.assertEqual([self.get_money(name)[0] for name in names], ["Cancelled"] * 2)
		self.assertEqual([self.get_money(name) for name in new_names], [("Confirmed", 300, "Paid")] * 2)
		self.assertEqual(self.get_notices(), [])
		self.assertRaisesRegex(frappe.ValidationError, "nothing to pay", self.start, again)

	def test_what_the_family_cancelled_stays_cancelled_and_is_a_credit(self):
		payment, names = self.order_both()
		with self.set_user(self.user):
			cancel_registration(names[1], "Sick or hurt")
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		payment.on_payment_authorized("Completed")
		self.assertEqual(self.get_money(names[1]), ("Cancelled", 0, "Refund Due"))
		self.assertEqual(self.get_totals(), (0, 300))
		[notice] = self.get_notices()
		self.assertIn("300.00", notice)

	def test_a_charge_counts_in_every_payment_mode(self):
		payment, names = self.order_both()
		self.let_time_run_out(*names)
		change_settings(payment_mode="Pay at Camp", payment_gateway=None)
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		payment.on_payment_authorized("Completed")
		self.assertEqual([self.get_money(name) for name in names], [("Confirmed", 300, "Paid")] * 2)
		# Nobody waits for money here, so the places were theirs before the payment was booked.
		self.assertEqual(self.get_queued(), [(name, "Reinstated") for name in names])

	def test_one_payment_closes_the_other_one_of_the_order(self):
		payment, _names = self.order_both(pay="Deposit")
		other = frappe.copy_doc(payment)
		other.save_by_code(
			household=self.household.name, status="Pending", amount=600, order_key=payment.order_key
		)
		other.db_set({"payment_gateway": GATEWAY, "payment_method": "Online"})
		log_charge(payment, 200)
		confirm_payment(payment.name)
		self.assertEqual((payment.reload().status, other.reload().status), ("Paid", "Cancelled"))

	def test_a_payment_is_doubted_while_test_cards_work_here(self):
		payment, _names = self.order_both()
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		with patch("campit.checkout.get_test_gateways", return_value=["Stripe-Test", GATEWAY]):
			confirm_payment(payment.name)
		self.assertEqual(payment.reload().status, "Paid")
		[notice] = self.get_notices()
		self.assertIn("Stripe-Test", notice)
		self.assertNotIn(GATEWAY, notice)


class TestErrors(CheckoutTestCase):
	def fail(self, payment: CmpPayment) -> str:
		"""The callback, which stops with an error when half is done."""
		frappe.db.savepoint("before_callback")
		undo = patch.object(frappe.db, "rollback", lambda: rollback(save_point="before_callback"))
		rollback = frappe.db.rollback
		stop = patch("campit.checkout.close_others", side_effect=frappe.ValidationError("half done"))
		with undo, stop:
			return payment.on_payment_authorized("Completed")

	def test_an_error_in_the_callback_leaves_nothing_half_done(self):
		payment, names = self.order_both()
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		self.assertEqual(self.fail(payment), f"/camp/register/done?order={payment.order_key}")
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Pending", "Pending"))
		# Payments stores what comes next, so "Completed" is stored first.
		self.commit.assert_called_once()
		self.assertEqual(
			self.enqueue.call_args.args[0], "campit.checkout.confirm_payment", self.enqueue.call_args_list
		)
		self.assertEqual(frappe.get_message_log(), [])

		reconcile_payments()
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Paid", "Confirmed"))


class TestReconcile(CheckoutTestCase):
	def test_the_job_finds_what_the_callback_missed(self):
		payment, _names = self.order_both()
		log_charge(payment, 600)
		reconcile_payments()
		self.assertEqual(payment.reload().status, "Paid")
		log_charge(payment, 600)
		self.enqueue.reset_mock()
		reconcile_payments()
		reconcile_payments()
		self.assertEqual(len(self.get_notices()), 1)

	def test_a_payment_that_nobody_made_is_cancelled_after_a_day(self):
		payment, _names = self.order_both()
		reconcile_payments()
		self.assertEqual(payment.reload().status, "Pending")
		payment.db_set("creation", add_days(now_datetime(), -2))
		check = self.pay(5)
		check.db_set("creation", add_days(now_datetime(), -2))
		reconcile_payments()
		self.assertEqual((payment.reload().status, check.reload().status), ("Cancelled", "Paid"))
		log_charge(payment, 600)
		reconcile_payments()
		self.assertEqual(payment.reload().status, "Paid")

	def test_an_error_stops_only_one_payment(self):
		done = []

		def confirm(name: str):
			done.append(name)
			if name == "first":
				raise ValueError

		with (
			patch.object(frappe.db, "rollback") as rollback,
			patch.object(frappe, "log_error") as log_error,
		):
			checkout.run_each(confirm, ["first", "second"])
		self.assertEqual((done, rollback.call_count, log_error.call_count), (["first", "second"], 1, 1))


class TestWithStripe(CheckoutTestCase):
	"""The code of the Payments app itself. Only Stripe, and the network, is a stand-in."""

	def setUp(self):
		super().setUp()
		name = frappe.generate_hash(length=8)
		settings = frappe.new_doc("Stripe Settings", gateway_name=name, publishable_key="none")
		settings.secret_key = "none"
		# Else it asks Stripe whether the keys are right.
		settings.flags.ignore_mandatory = True
		settings.insert()
		change_settings(payment_gateway=f"Stripe-{name}")
		self.gateway.validate_transaction_currency.side_effect = settings.validate_transaction_currency
		self.gateway.get_payment_url.side_effect = settings.get_payment_url
		self.stripe = self.enterContext(patch("stripe.Charge.create"))
		self.stripe.return_value.captured = True

	def pay_by_card(self, payment: CmpPayment, **changed) -> dict:
		"""What the browser sends back from the address of the checkout, with the *changed* values."""
		address = urlparse(self.start(payment))
		self.assertEqual(address.path.strip("./"), "stripe_checkout")
		asked = dict(parse_qsl(address.query))
		self.assertFalse(set(stripe_checkout.expected_keys) - set(asked))
		with self.set_user("Guest"):
			return stripe_checkout.make_payment(
				"token",
				json.dumps({**asked, **changed}),
				asked["reference_doctype"],
				asked["reference_docname"],
				asked["payment_gateway"],
			)

	def test_a_charge_confirms_the_places(self):
		payment, names = self.order_both()
		answer = self.pay_by_card(payment, redirect_to="https://evil.example.com")
		self.assertEqual(self.stripe.call_args.kwargs["amount"], 60000)
		self.assertIn(payment.name, self.stripe.call_args.kwargs["description"])
		self.assertEqual(answer["status"], "Completed")
		[page] = [
			value for key, value in parse_qsl(urlparse(answer["redirect_to"]).query) if key == "redirect_to"
		]
		self.assertEqual(page, f"/camp/register/done?order={payment.order_key}")
		self.assertEqual([self.get_money(name) for name in names], [("Confirmed", 300, "Paid")] * 2)

	def test_a_changed_amount_books_nothing(self):
		payment, names = self.order_both()
		self.enqueue.reset_mock()
		self.pay_by_card(payment, amount="5")
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Pending", "Pending"))
		[notice] = self.get_notices()
		self.assertIn("5.00", notice)

	def test_a_refused_card_changes_nothing(self):
		payment, names = self.order_both()
		self.stripe.side_effect = ValueError("Your card was declined.")
		with patch.object(frappe, "log_error"):
			answer = self.pay_by_card(payment)
		self.assertTrue(answer["redirect_to"].startswith("payment-failed"))
		self.assertIn("register%2Fdone", answer["redirect_to"])
		self.assertEqual((payment.reload().status, self.get_money(names[0])[0]), ("Pending", "Pending"))
		self.stripe.side_effect = None
		self.pay_by_card(payment)
		self.assertEqual(payment.reload().status, "Paid")


class TestSetup(CheckoutTestCase):
	def test_a_currency_without_cents_cannot_be_paid_by_card(self):
		self.assertIsNone(get_card_problem())
		get_default = frappe.db.get_default
		with patch.object(
			frappe.db,
			"get_default",
			lambda key, *args: "JPY" if key == "currency" else get_default(key, *args),
		):
			self.assertIn("currency", get_card_problem())
			registration = self.register(self.week)
		self.assertEqual(registration.status, "Confirmed")

	def test_braintree_and_no_gateway_are_named(self):
		change_settings(payment_gateway=None)
		self.assertIn("Payment Gateway", get_card_problem())
		gateway = {"doctype": "Payment Gateway", "gateway": "Braintree-Test"}
		frappe.get_doc({**gateway, "gateway_settings": "Braintree Settings"}).insert()
		change_settings(payment_gateway="Braintree-Test")
		self.assertIn("Braintree", get_card_problem())

	def test_a_camp_that_opens_with_test_cards_hears_of_it(self):
		publishable = {"publishable_key": "pk_test_none", "gateway_name": "Trial"}
		frappe.get_doc({"doctype": "Stripe Settings", **publishable}).db_insert()
		self.assertIn("Stripe-Trial", get_test_gateways())
		frappe.clear_messages()
		with patch("campit.cmp_camp.doctype.cmp_session.cmp_session.can_send_email", return_value=True):
			make_session(capacity=10, publish=1).insert()
			self.assertIn("Stripe-Trial", str(frappe.get_message_log()))
			frappe.clear_messages()
			change_settings(payment_mode="Pay at Camp")
			make_session(capacity=10, publish=1).insert()
		self.assertNotIn("Stripe-Trial", str(frappe.get_message_log()))

	def test_an_hour_is_enough_to_find_the_card(self):
		"""The hold of a new order and of a new checkout are the same, or giving up would not end it."""
		payment, names = self.order_both()
		self.start(payment)
		hold = get_datetime(self.get_money(names[0], "hold_expires_on")[0])
		self.assertLessEqual(hold, add_to_date(now_datetime(), hours=HOLD_HOURS))
		self.let_time_run_out(names[0])
		self.assertEqual(self.get_money(names[0], "cancel_reason")[0], HOLD_OVER)
