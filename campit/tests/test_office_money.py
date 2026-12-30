# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office does with money on a form, and who may do it."""

import json
from functools import partial
from unittest.mock import patch

import frappe
from frappe import client
from frappe.desk import reportview
from frappe.desk.form.load import getdoc
from frappe.desk.listview import get_group_by_count
from frappe.desk.search import search_widget
from frappe.handler import run_doc_method
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate, set_request
from frappe.www.printview import get_html_and_style

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_user
from campit.tests.test_orders import make_line

REGISTRATION = "Cmp Registration"
# In all that a family or the office wrote on a registration.
NOTE = "Okapinote"
WRITTEN = ("notes", "override_reason", "roommate_request", "cancel_reason")


def get_stored(registration: Document | str) -> Document:
	name = registration if isinstance(registration, str) else registration.name
	return frappe.get_doc("Cmp Registration", name)


class OfficeMoneyTestCase(MoneyTestCase):
	def setUp(self):
		super().setUp()
		self.finance = make_user("Camp Treasurer")
		self.manager = make_user("Camp Office")
		self.staff = make_user("Camp Counselor")

	def get_queued(self, method: str, action) -> list[dict]:
		"""The arguments of each job of *method* that *action* queues."""
		with patch("frappe.enqueue") as enqueue:
			action()
		return [call.kwargs for call in enqueue.call_args_list if call.args[0].endswith(method)]


class TestPayAtCamp(OfficeMoneyTestCase):
	def test_an_order_is_confirmed_unpaid_and_a_check_marks_every_line_paid(self):
		week = self.make_week(300)
		order = self.order(make_line(self.anna, week), make_line(self.ben, week))
		names = [row["name"] for row in order["registrations"]]
		for name in names:
			self.assertEqual(self.get_money(name), ("Confirmed", 0, "Unpaid"))

		self.pay(600)
		for name in names:
			self.assertEqual(self.get_money(name), ("Confirmed", 300, "Paid"))

	def test_camp_staff_records_no_payment(self):
		with self.set_user(self.staff):
			self.assertFalse(frappe.has_permission("Cmp Payment", "create"))
			payment = frappe.new_doc("Cmp Payment")
			payment.update({"household": self.household.name, "amount": 10, "payment_method": "Cash"})
			self.assertRaises(frappe.PermissionError, payment.insert)

	def test_the_forms_show_the_account_only_to_who_may_see_money(self):
		registration = self.register(self.make_week(300))
		self.pay(100)
		for user, account in ((self.manager, {"balance": 200, "credit": 0}), (self.staff, None)):
			with self.set_user(user):
				document = get_stored(registration)
				document.run_method("onload")
				shown = (document.get("__onload") or {}).get("account")
			self.assertEqual(shown and {key: shown[key] for key in ("balance", "credit")}, account)


class TestWhatTheTreasurerReads(OfficeMoneyTestCase):
	def test_money_and_names_and_not_what_a_form_or_a_family_says(self):
		"""Which form is open, whether the pickup list is, why a camper stays at home, and what somebody wrote: only
		the office reads it.
		"""
		registration = self.register(self.make_week(300))
		registration.db_set({"forms_status": "Missing", "missing_items": "Health form"})
		registration.db_set(dict.fromkeys(WRITTEN, NOTE))
		self.register(self.make_week(300, 60)).cancel("Broke his leg")
		self.household.db_set("pickup_confirmed_on", nowdate())
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		for doctype, fields in (
			(REGISTRATION, ("forms_status", "missing_items", *WRITTEN)),
			("Cmp Household", ("pickup_confirmed_on",)),
		):
			link = "name" if doctype == "Cmp Household" else "household"
			for user, is_read in (
				(self.finance, False),
				(make_user("Camp Nurse"), False),
				(self.manager, True),
			):
				with self.subTest(doctype, user=user), self.set_user(user):
					own = {link: self.household.name}
					rows = frappe.get_list(doctype, filters=own, fields=["*"])
					self.assertTrue(rows)
					self.assertEqual([field in rows[0] for field in fields], [is_read] * len(fields))
					for row in rows:
						frappe.local.response = frappe._dict(docs=[])
						getdoc(doctype, row.name)
						[shown] = frappe.local.response.docs
						if not is_read:
							self.assertFalse([field for field in fields if shown.get(field)])
							self.assertNotIn("items", shown.get("__onload") or {})
					for field in fields:
						find = partial(frappe.get_list, doctype, filters={**own, field: ("is", "set")})
						if is_read:
							self.assertTrue(find())
						else:
							self.assertRaises(frappe.PermissionError, find)

	def make_written_registration(self) -> Document:
		registration = self.register(self.make_week(300))
		registration.db_set(dict.fromkeys(WRITTEN, NOTE))
		row = {"doctype": "Cmp Answer", "parenttype": REGISTRATION, "parent": registration.name}
		row = {
			**row,
			"parentfield": "answers",
			"idx": 1,
			"label": "Why camp?",
			"question": "why",
			"answer": NOTE,
		}
		frappe.get_doc(row).db_insert()
		return registration.reload()

	def test_no_way_of_frappe_leads_to_what_somebody_wrote(self):
		name = self.make_written_registration().name
		answers = "`tabCmp Answer`.`answer`"
		like = ("like", f"%{NOTE}%")
		for local in ("form_dict", "response"):
			self.addCleanup(setattr, frappe.local, local, getattr(frappe.local, local, None))

		def view(fields: list[str], **values):
			fields = json.dumps(["`tabCmp Registration`.`name`", *fields])
			frappe.local.form_dict = frappe._dict(doctype=REGISTRATION, fields=fields, **values)
			return reportview.get()

		reads = {
			"the form": lambda: getdoc(REGISTRATION, name),
			"the record": lambda: client.get(REGISTRATION, name),
			"the print": lambda: get_html_and_style(REGISTRATION, name),
			"the report view of the notes": lambda: view(["`tabCmp Registration`.`notes`"]),
			"the report view of the answers": lambda: view([answers]),
			"a list with the answers": lambda: client.get_list(
				REGISTRATION, fields=[{"answers": ["answer"]}]
			),
			"the groups of a list": lambda: get_group_by_count(REGISTRATION, "[]", "notes"),
		}
		# Each finds the registration, and so tells what is in it.
		finds = {
			"a count": lambda: client.get_count(REGISTRATION, filters={"notes": like}),
			"a list by an answer": lambda: client.get_list(
				REGISTRATION, filters=[["Cmp Answer", "answer", *like]]
			),
			"the report view by an answer": lambda: view(
				[], filters=json.dumps([["Cmp Answer", "answer", *like]])
			),
			"a search": lambda: search_widget(REGISTRATION, "", filters={"notes": like}),
		}
		# Frappe gives the text of a single row to nobody.
		rows = partial(client.get_list, "Cmp Answer", parent=REGISTRATION, fields=["answer", "label"])

		def ask(call) -> str:
			frappe.local.response, frappe.local.message_log = frappe._dict(docs=[]), []
			try:
				answer = call()
			except frappe.PermissionError as error:
				answer = str(error)
			return frappe.as_json([answer, frappe.local.response, frappe.local.message_log])

		for user, is_read in ((self.finance, False), (make_user("Camp Nurse"), False), (self.manager, True)):
			for way, call in reads.items():
				with self.subTest(way, user=user), self.set_user(user):
					self.assertEqual(NOTE in ask(call), is_read)
			for way, call in finds.items():
				with self.subTest(way, user=user), self.set_user(user):
					if is_read:
						self.assertTrue(call())
					else:
						self.assertRaises(frappe.PermissionError, call)
			with self.subTest("the rows of the answers", user=user), self.set_user(user):
				self.assertNotIn(NOTE, ask(rows))

	def test_a_change_of_money_keeps_what_the_treasurer_does_not_read(self):
		"""The form sends the registration as Camp Finance has it, so without the notes and the answers."""
		registration = self.make_written_registration()
		for name in ("request", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		set_request(path="/", method="POST")
		with self.set_user(self.finance):
			frappe.local.response = frappe._dict(docs=[])
			getdoc(REGISTRATION, registration.name)
			[shown] = frappe.local.response.docs
			frappe.local.response = frappe._dict(docs=[])
			run_doc_method("adjust", docs=frappe.as_json(shown), args={"amount": -20, "reason": "Two shirts"})
			self.assertNotIn(NOTE, frappe.as_json(frappe.local.response))

		stored = get_stored(registration)
		self.assertEqual((stored.adjustment, stored.adjustment_reason), (-20, "Two shirts"))
		self.assertEqual([stored.get(field) for field in WRITTEN], [NOTE] * len(WRITTEN))
		self.assertEqual([row.answer for row in stored.answers], [NOTE])


class TestOfferItFreely(OfficeMoneyTestCase):
	def test_a_priced_camp_week_becomes_free_and_what_was_paid_is_credit(self):
		week = self.make_week(300)
		registration = self.register(week)
		self.pay(100)
		with self.set_user(self.manager):
			self.assertEqual(frappe.get_doc("Cmp Session", week.name).offer_it_freely(), 1)

		self.assertEqual(self.get_money(registration, "discount", "amount_due"), (300, 0))
		self.assertEqual(self.get_totals(), (0, 100))

		later = self.register(week, self.ben)
		self.assertEqual(self.get_money(later, "status", "amount_due"), ("Confirmed", 0))

	def test_only_a_camp_manager_offers_it(self):
		week = self.make_week(300)
		with self.set_user(self.finance):
			document = frappe.get_doc("Cmp Session", week.name)
			self.assertRaises(frappe.PermissionError, document.offer_it_freely)


class TestOfferItFreelyOnline(OfficeMoneyTestCase):
	mode = "Online"

	def test_a_held_place_is_confirmed_and_its_family_hears_of_it(self):
		week = self.make_week(300)
		order = self.order(make_line(self.anna, week))
		name = order["registrations"][0]["name"]
		self.assertEqual(self.get_money(name, "status"), ("Pending",))

		def offer():
			with self.set_user(self.manager):
				frappe.get_doc("Cmp Session", week.name).offer_it_freely()

		emails = self.get_queued("send_order", offer)
		self.assertEqual([email["order_key"] for email in emails], [get_stored(name).order_key])
		self.assertEqual(self.get_money(name, "status", "amount_due"), ("Confirmed", 0))


class TestChanges(OfficeMoneyTestCase):
	def test_camp_finance_takes_money_off_and_a_manager_may_not(self):
		registration = self.register(self.make_week(300))
		with self.set_user(self.manager):
			self.assertRaises(frappe.PermissionError, get_stored(registration).adjust, -50, "Volunteer")
		with self.set_user(self.finance):
			self.assertRaises(frappe.ValidationError, get_stored(registration).adjust, -50, " ")
			get_stored(registration).adjust(-50, "Volunteer")
		self.assertEqual(self.get_money(registration, "adjustment", "amount_due"), (-50, 250))
		# Camp Health reads the comments of a registration, and no money.
		comments = {"reference_name": registration.name, "comment_type": "Comment"}
		self.assertFalse(frappe.db.exists("Comment", comments))

	def test_the_camp_keeps_no_more_than_the_price_of_a_cancelled_one(self):
		registration = self.register(self.make_week(300))
		registration.cancel("Ill")
		with self.set_user(self.finance):
			self.assertRaises(frappe.ValidationError, get_stored(registration).adjust, 301, "Late")
			get_stored(registration).adjust(40, "Late")
		fields = ("status", "cancellation_fee", "adjustment_reason")
		self.assertEqual(self.get_money(registration, *fields), ("Cancelled", 40, "Late"))
		self.assertEqual(self.get_totals(), (40, 0))

	def test_a_sponsor_pays_a_part_and_then_nothing_again(self):
		church = make_organization()
		registration = self.register(self.make_week(300))
		with self.set_user(self.finance):
			get_stored(registration).set_sponsor(church.name, 100)
		self.assertEqual(self.get_money(registration, "amount_due", "sponsor_amount"), (200, 100))
		self.assertEqual(self.get_totals(church), (100, 0))

		with self.set_user(self.finance):
			get_stored(registration).set_sponsor(None, 0)
		self.assertEqual(self.get_money(registration, "amount_due", "sponsor_amount"), (300, 0))
		self.assertEqual(self.get_totals(church), (0, 0))


class TestRefunds(OfficeMoneyTestCase):
	def test_a_partial_refund_opens_the_balance_again(self):
		registration = self.register(self.make_week(300))
		payment, yesterday = self.pay(300), add_days(nowdate(), -1)
		with self.set_user(self.finance):
			frappe.get_doc("Cmp Payment", payment.name).record_refund(100, "Sick", yesterday)
			frappe.get_doc("Cmp Payment", payment.name).record_refund(50, "Sick again")

		self.assertEqual(self.get_money(registration), ("Confirmed", 150, "Unpaid"))
		self.assertEqual(self.get_totals(), (150, 0))
		stored = frappe.get_doc("Cmp Payment", payment.name)
		self.assertEqual((stored.status, stored.refund_amount), ("Paid", 150))
		self.assertEqual(
			[(row.refunded_on, row.amount, row.reason) for row in stored.refunds],
			[(getdate(yesterday), 100, "Sick"), (getdate(), 50, "Sick again")],
		)

	def test_the_dialog_proposes_what_the_account_has_as_credit(self):
		"""And not what the camp keeps as its fee, or what pays for someone else."""

		def get_proposed(payment) -> float:
			document = frappe.get_doc("Cmp Payment", payment.name)
			document.run_method("onload")
			return document.get_onload("refundable")

		week = self.make_week(300, cancellation_fee=50)
		registration, first, second = self.register(week), self.pay(100), self.pay(220)
		with self.set_user(self.finance):
			self.assertEqual([get_proposed(first), get_proposed(second)], [20, 20])
		registration.cancel("Sick")
		with self.set_user(self.finance):
			self.assertEqual([get_proposed(first), get_proposed(second)], [100, 220])
			frappe.get_doc("Cmp Payment", first.name).record_refund(100, "Sick")
			self.assertEqual([get_proposed(first), get_proposed(second)], [0, 170])

	def test_a_camp_manager_records_no_refund_and_nobody_more_than_was_paid(self):
		payment = self.pay(100)
		with self.set_user(self.manager):
			document = frappe.get_doc("Cmp Payment", payment.name)
			self.assertRaises(frappe.PermissionError, document.record_refund, 10, "Sick")
		with self.set_user(self.finance):
			document = frappe.get_doc("Cmp Payment", payment.name)
			self.assertRaises(frappe.ValidationError, document.record_refund, 101, "Sick")


class TestHelpWithTheCost(OfficeMoneyTestCase):
	def ask(self, amount: float) -> list[str]:
		week = self.make_week(300)
		cart = {"aid": {"amount": amount, "reason": "One income this year"}}
		order = self.order(make_line(self.anna, week), make_line(self.ben, week), **cart)
		return [row["name"] for row in order["registrations"]]

	def test_a_family_cannot_give_itself_help(self):
		registration = self.register(self.make_week(300))
		with self.set_user(self.user):
			document = get_stored(registration)
			self.assertRaises(frappe.PermissionError, document.award_aid, 300)
			document.aid_amount = 300
			document.save(ignore_permissions=True)
		self.assertEqual(self.get_money(registration, "aid_amount", "amount_due"), (0, 300))

	def test_camp_finance_hears_of_a_request(self):
		with patch("campit.orders.notify_finance") as notify:
			names = self.ask(400)
		notify.assert_called_once()
		self.assertEqual(notify.call_args.args[:2], ("Cmp Registration", names[0]))

	def test_one_answer_lowers_both_lines_confirms_them_and_sends_one_email(self):
		first, second = self.ask(400)
		self.assertEqual(self.get_money(first, "status"), ("Pending",))

		def award():
			with self.set_user(self.finance):
				get_stored(second).award_aid(350)

		emails = self.get_queued("send_aid_answer", award)
		self.assertEqual([email["registration"] for email in emails], [first])
		self.assertEqual(self.get_money(first, "aid_amount", "amount_due"), (300, 0))
		self.assertEqual(self.get_money(second, "aid_amount", "amount_due"), (50, 250))
		for name in (first, second):
			self.assertEqual(self.get_money(name, "status"), ("Confirmed",))
		self.assertEqual(self.get_totals(), (250, 0))

	def test_a_free_camp_week_leaves_nobody_waiting_for_an_answer(self):
		first = self.ask(400)[0]
		week = get_stored(first).event
		with self.set_user(self.manager):
			frappe.get_doc("Cmp Session", week).offer_it_freely()
		self.assertEqual(self.get_money(first, "status", "amount_due"), ("Confirmed", 0))
		# Else the daily job would go on to spare the household its reminders.
		self.assertTrue(get_stored(first).aid_answered_on)

	def test_no_more_help_than_the_lines_cost(self):
		first = self.ask(100)[0]
		with self.set_user(self.finance):
			self.assertRaises(frappe.ValidationError, get_stored(first).award_aid, 601)
			get_stored(first).award_aid(0)
		self.assertEqual(self.get_money(first, "status", "amount_due"), ("Confirmed", 300))


class TestGroupPays(OfficeMoneyTestCase):
	def test_the_family_owes_nothing_and_the_leader_pays_every_line(self):
		week = self.make_week(300)
		church = make_organization()
		group = make_group(week, organization=church.name, payer="Group Pays")
		cart = {"join_code": group.join_code}
		order = self.order(make_line(self.anna, week), make_line(self.ben, week), **cart)
		names = [row["name"] for row in order["registrations"]]
		self.assertEqual((order["due"], order["payment"]), (0, None))
		self.assertEqual(self.get_totals(), (0, 0))
		self.assertEqual(self.get_totals(church), (600, 0))

		self.pay(600, church, group_reservation=group.name)
		for name in names:
			self.assertEqual(self.get_money(name, "sponsor_paid", "payment_status"), (300, "Paid"))

	def test_who_pays_stays_once_a_camper_has_joined(self):
		week = self.make_week(300)
		group = make_group(week)
		group.payer = "Group Pays"
		group.save()
		self.register(week, group_reservation=group.name)

		group.reload()
		group.payer = "Each Family"
		self.assertRaises(frappe.ValidationError, group.save)
