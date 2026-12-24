# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The emails about money: who gets them, when, with which amounts, and that their copies hide the amounts."""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_months, date_diff, getdate, nowdate

from campit.cmp_camp import delivery
from campit.cmp_camp.email_templates import insert_starter_templates
from campit.cmp_camp.forms_reminder import send_forms_reminder
from campit.cmp_camp.sending import send_change, send_order
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued
from campit.cmp_money import account, reminders
from campit.cmp_money.reminders import send_aid_answer, send_balance_reminders, send_receipt
from campit.tests.money import GATEWAY, MoneyTestCase, change_settings
from campit.tests.people import make_household, make_person
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_orders import make_key
from campit.tests.test_sample_data import make_email_account


@contextmanager
def on_day(day):
	"""Run what decides about days to pay as if today were *day*."""

	def get_day(value=None):
		return getdate(value) if value else day

	with patch.object(reminders, "getdate", get_day), patch.object(account, "getdate", get_day):
		yield


class EmailTestCase(MoneyTestCase):
	def setUp(self):
		super().setUp()
		make_email_account()
		insert_starter_templates()
		# A job commits what it did; a test must not.
		self.enterContext(patch.object(delivery, "store"))
		self.mother.db_set("primary_email", f"{frappe.generate_hash(length=10)}@example.com")
		self.address = self.mother.primary_email

	def get_copies(self) -> list[str]:
		"""What the timeline of the mother keeps."""
		filters = {"reference_doctype": "Cmp Person", "reference_name": self.mother.name}
		return frappe.get_all("Communication", filters=filters, pluck="content", order_by="creation")

	def get_reminders(self) -> list[str]:
		filters = {"send_key": ("like", f"balance-{self.household.name}-%")}
		return frappe.get_all("Cmp Message", filters=filters, pluck="name", order_by="creation")

	def run_days(self, first, last, on_reminder=None) -> list:
		"""The days of *first* to *last* on which the daily job made a reminder."""
		found, day = [], getdate(first)
		while day <= getdate(last):
			before = len(self.get_reminders())
			with on_day(day):
				send_balance_reminders()
				if len(self.get_reminders()) > before:
					found.append(day)
					if on_reminder:
						on_reminder()
			day = getdate(add_days(day, 1))
		return found


class TestReminders(EmailTestCase):
	def test_a_monthly_plan_with_three_months_left_reminds_before_each_date_and_once(self):
		self.household.db_set("payment_plan", "Monthly")
		# The last day to pay is two months and ten days from now: three monthly parts.
		week = self.make_week(300, date_diff(add_days(add_months(nowdate(), 2), 24), nowdate()))
		self.register(week)
		last_day = getdate(add_days(week.start_date, -14))
		due_days = [getdate(add_months(last_day, -months)) for months in (2, 1, 0)]

		days = self.run_days(nowdate(), last_day, on_reminder=lambda: self.pay(100))
		self.assertEqual(days, [getdate(add_days(due, -5)) for due in due_days])
		# Paid in full, so nothing shortly before the start.
		self.assertEqual(self.run_days(add_days(last_day, 1), week.start_date), [])

	def test_pay_in_full_reminds_on_the_last_day_and_shortly_before_the_start(self):
		week = self.make_week(300, 40)
		self.register(week)
		days = self.run_days(nowdate(), add_days(week.start_date, 10))
		self.assertEqual(
			days, [getdate(add_days(week.start_date, -14)), getdate(add_days(week.start_date, -3))]
		)
		# The job of the same day again.
		with on_day(days[-1]):
			send_balance_reminders()
		self.assertEqual(len(self.get_reminders()), 2)

	def test_the_email_says_the_open_amount_and_the_copy_does_not(self):
		week = self.make_week(300, 10)
		self.register(week)
		self.pay(100)
		send_balance_reminders()
		[name] = self.get_reminders()
		delivery.deliver(name)

		[email] = get_queued(self.address)
		self.assertIn("200.00", email["text"])
		self.assertIn("at camp", email["text"])
		self.assertNotIn("/camp/account", email["html"])
		[copy] = self.get_copies()
		self.assertNotIn("200.00", copy)
		self.assertIn("***", copy)

	def test_online_links_to_the_account(self):
		change_settings(payment_mode="Online", payment_gateway=GATEWAY)
		self.register(self.make_week(300, 10), by_code=False)
		send_balance_reminders()
		delivery.deliver(self.get_reminders()[0])
		[email] = get_queued(self.address)
		self.assertIn("/camp/account", email["html"])

	def test_nobody_is_reminded_about_little_or_while_help_is_asked_or_when_camp_is_free(self):
		registration = self.register(self.make_week(300, 10))
		registration.db_set("aid_requested", 1)
		send_balance_reminders()
		registration.db_set("aid_requested", 0)
		set_payment_mode("Free")
		send_balance_reminders()
		set_payment_mode("Pay at Camp")
		self.pay(299.5)
		send_balance_reminders()
		self.assertEqual(self.get_reminders(), [])


class TestOneReminderADay(EmailTestCase):
	"""Anna goes to a camp week for which the money is due today, and a form is missing."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		frappe.db.delete("Cmp Message", {"send_key": ("like", "forms-%")})
		self.enterContext(patch.object(delivery, "queue", delivery.deliver))
		make_form(title="Travel", needed_for="Every Camper")
		self.week = self.make_week(300, 14, health_form_needed="Not Needed")
		self.register(self.week)

	def test_the_money_goes_first_and_the_forms_wait_for_the_next_week(self):
		noah = make_person("Noah", 9)
		joan = make_person("Joan", 38, primary_email=f"{frappe.generate_hash(length=10)}@example.com")
		other = make_household("Next Door", {joan.name: "Adult", noah.name: "Child"})
		self.register(self.week, noah, household=other.name)
		self.pay(300, other)
		send_balance_reminders()
		self.assertEqual(len(self.get_reminders()), 1)
		send_forms_reminder()
		# Joan has paid, and hears of the form.
		self.assertEqual([len(get_queued(address)) for address in (self.address, joan.primary_email)], [1, 1])

		for name in (
			*self.get_reminders(),
			*frappe.get_all("Cmp Message", {"send_key": ("like", "forms-%")}, pluck="name"),
		):
			frappe.db.set_value("Cmp Message", name, "creation", add_days(nowdate(), -7))
		frappe.db.set_value("Cmp Message", {"send_key": ("like", "forms-%")}, "send_key", "forms-2020-W01")
		send_forms_reminder()
		self.assertEqual(len(get_queued(self.address)), 2)

	def test_the_money_waits_a_day_when_the_forms_went_first(self):
		send_forms_reminder()
		send_balance_reminders()
		self.assertEqual((self.get_reminders(), len(get_queued(self.address))), ([], 1))
		with on_day(getdate(add_days(nowdate(), 1))):
			frappe.db.set_value(
				"Communication", {"creation": (">=", nowdate())}, "creation", add_days(nowdate(), -1)
			)
			send_balance_reminders()
		self.assertEqual(len(self.get_reminders()), 1)

	def test_the_money_does_not_wait_beyond_its_last_day(self):
		"""Tomorrow the reminder shortly before camp takes the place of this one."""
		send_forms_reminder()
		with on_day(getdate(add_days(self.week.start_date, -4))):
			send_balance_reminders()
		self.assertEqual(len(self.get_reminders()), 1)
		with on_day(getdate(add_days(self.week.start_date, -1))):
			send_balance_reminders()
		self.assertEqual(len(self.get_reminders()), 2)


class TestReceiptsAndAnswers(EmailTestCase):
	def test_a_receipt_says_what_was_paid_and_for_what(self):
		self.register(self.make_week(300, 30, title="Junior Week"))
		payment = self.pay(350)
		send_receipt(payment.name)

		[email] = get_queued(self.address)
		for words in ("Anna Testfamily, Junior Week", "350.00", "300.00", "Credit", "50.00", "Check"):
			self.assertIn(words, email["text"])
		[copy] = self.get_copies()
		self.assertNotIn("350.00", copy)
		self.assertIn("Junior Week", copy)

	def test_a_payer_who_sees_no_account_reads_only_about_their_own_campers(self):
		week = self.make_week(300, 30, title="Junior Week")
		self.register(week)
		self.register(self.make_week(100, 60, title="Family Week"), self.mother)
		olga = f"{frappe.generate_hash(length=10)}@example.com"
		send_receipt(self.pay(350, payer_name="Grandma Olga", email=olga).name)
		[email] = get_queued(olga)
		self.assertIn("Testfamily: ", email["text"])
		self.assertIn("350.00", email["text"])
		for words in ("Anna", "Junior Week", "Family Week", "Still to pay", "300.00", "50.00 "):
			self.assertNotIn(words, email["text"])

		paul, key = self.add_paul(), make_key()
		self.register(week, self.paul, person=self.paul.name, order_key=key)
		send_receipt(self.pay(320, person=self.paul.name, order_key=key).name)
		[email] = get_queued(paul)
		self.assertRegex(email["text"], r"Paul Testfamily, Junior Week: [^:]*300\.00")
		self.assertRegex(email["text"], r"Testfamily: [^:]*20\.00")
		for words in ("Anna", "Family Week", "Still to pay"):
			self.assertNotIn(words, email["text"])

	def test_the_answer_about_help_says_how_much(self):
		registration = self.register(self.make_week(300), order_key=make_key())
		registration.db_set({"aid_amount": 120, "amount_due": 180})
		send_aid_answer(registration.name)
		[email] = get_queued(self.address)
		self.assertIn("120.00", email["text"])
		self.assertIn("180.00", email["text"])

		registration.db_set({"aid_amount": 0, "amount_due": 300})
		send_aid_answer(registration.name)
		self.assertIn("can't help", get_queued(self.address)[-1]["text"])

	def add_paul(self) -> str:
		"""An Other Adult of the household. Returns his address."""
		address = f"{frappe.generate_hash(length=10)}@example.com"
		self.paul = make_person("Paul", 30, primary_email=address)
		self.household.reload().append("members", {"member": self.paul.name, "household_role": "Other Adult"})
		self.household.save()
		return address

	def test_who_asked_for_help_gets_the_answer(self):
		paul, week = self.add_paul(), self.make_week(300)
		own = self.register(week, self.paul, order_key=make_key(), person=self.paul.name)
		own.db_set({"aid_amount": 120, "amount_due": 180})
		send_aid_answer(own.name)
		[email] = get_queued(paul)
		self.assertIn("120.00", email["text"])
		# The parents did not ask, and Paul is no child of theirs.
		self.assertEqual(get_queued(self.address), [])

		# The office asks for him: then the parent hears of it, who sees the account that pays.
		by_office = self.register(self.make_week(300, 60), self.paul, person=self.mother.name)
		by_office.db_set({"aid_amount": 70, "amount_due": 230})
		send_aid_answer(by_office.name)
		self.assertIn("70.00", get_queued(self.address)[0]["text"])
		self.assertEqual(len(get_queued(paul)), 1)

	def test_who_is_no_guardian_any_more_gets_no_answer_about_a_child(self):
		registration = self.register(self.make_week(300), order_key=make_key(), person=self.mother.name)
		self.household.reload().members[0].is_guardian = 0
		self.household.save()
		send_aid_answer(registration.name)
		self.assertEqual(get_queued(self.address), [])

	def test_a_confirmation_says_what_is_paid_and_open_to_adults_only(self):
		key = make_key()
		self.register(self.make_week(300), order_key=key)
		self.pay(100)
		send_order(key)
		[email] = get_queued(self.address)
		self.assertIn("Still to pay: ", email["text"])
		self.assertIn("200.00", email["text"])
		self.assertIn("100.00", email["text"])

		self.household.members[0].db_set("household_role", "Other Adult")
		send_order(key)
		self.assertNotIn("200.00", get_queued(self.address)[-1]["text"])

	def test_a_cancellation_says_what_the_camp_keeps_and_what_is_credit(self):
		paul, week = self.add_paul(), self.make_week(300, cancellation_fee=50)
		anna, own = self.register(week), self.register(week, self.paul)
		self.pay(600)
		for registration, address in ((anna, self.address), (own, paul)):
			registration.reload().cancel("Sick")
			send_change(registration.name, "Cancelled")
			self.assertIn("is cancelled", get_queued(address)[0]["text"])
		email = get_queued(self.address)[0]["text"]
		self.assertRegex(email, r"keeps\s+\S*50\.00")
		self.assertRegex(email, r"credit\s+of\s+\S*250\.00")
		# Paul does not see the account.
		self.assertNotIn(".00", get_queued(paul)[0]["text"])

	def test_who_has_a_place_and_must_pay_soon_is_not_told_to_wait_for_the_camp(self):
		change_settings(payment_mode="Online", payment_gateway=GATEWAY)
		registration = self.register(self.make_week(300))
		self.assertEqual(registration.status, "Pending")
		for kind, words in (("Promoted", "there is a place for Anna"), ("Reinstated", "is registered for")):
			with self.subTest(kind):
				send_change(registration.name, kind)
				email = get_queued(self.address)[-1]["text"]
				self.assertIn(words, email)
				self.assertIn("Your place is held until", email)
				self.assertNotIn("The camp looks at", email)

	def test_a_free_camp_says_nothing_about_money(self):
		set_payment_mode("Free")
		key = make_key()
		self.register(self.make_week(300), order_key=key)
		send_order(key)
		self.assertNotIn("pay", get_queued(self.address)[0]["text"].lower())


class TestUnpaidBalance(EmailTestCase):
	def test_the_office_writes_to_everyone_who_owes_with_their_amount(self):
		self.register(self.make_week(300))
		message = frappe.get_doc(
			{
				"doctype": "Cmp Message",
				"send_to": "Unpaid Balance",
				"household": self.household.name,
				"subject": "Camp",
				"message": "<p>Hello {{ first_name }}, {{ amount }} is open.</p>",
				"purpose": "Camp Updates",
			}
		).insert()
		self.assertEqual([row.address for row in message.get_reach().waiting], [self.address])
		message.save_by_code(status="Sending")
		delivery.deliver(message.name)
		self.assertRegex(get_queued(self.address)[0]["text"], r"300\.00\s+is open")

		set_payment_mode("Free")
		self.assertRaises(frappe.ValidationError, frappe.get_doc(message.doctype, message.name).save)
