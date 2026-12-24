# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Staff pay nothing for camp, and the account of a family stays as it is when one of them serves. Whoever looks after
the money reads nothing of an application, a staff check or a pickup restriction.
"""

from unittest.mock import patch

import frappe
from frappe.desk.form.load import getdoc
from frappe.desk.query_report import run
from frappe.utils import add_days, cstr, getdate

from campit.account_page import get_account, get_placed_order
from campit.cmp_camp import delivery
from campit.cmp_camp.doctype.cmp_form_response.cmp_form_response import CmpFormResponse
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import APPLICATION
from campit.cmp_camp.forms_reminder import send_forms_reminder
from campit.cmp_camp.readiness import DEPOSIT, HEALTH_FORM, get_items
from campit.cmp_camp.sending import send_change, send_order
from campit.cmp_camp.staff import UNDER_AGE, add_staff
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.cmp_money.numbers import get_month_card, get_open_card, get_refunds_card
from campit.cmp_money.reminders import send_balance_reminders
from campit.cmp_money.statements import get_camp_statement
from campit.cmp_money.test_money_papers import REPORTS
from campit.cmp_money.test_reminders import EmailTestCase, on_day
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.forms_page import get_forms
from campit.groups import get_groups
from campit.home import get_home, get_pass
from campit.orders import get_quote
from campit.roles import STAFF_PROFILE, grant_camp_access
from campit.tests.money import change_settings, take_payments
from campit.tests.people import make_person, make_user
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_orders import make_key, make_line

SELECTIONS = [
	{"selection": "Camper", "price": 300},
	{"selection": "Counselor", "is_staff": 1},
	{"selection": "Cook", "is_staff": 1},
]
AMOUNTS = (
	"price",
	"discount",
	"adjustment",
	"aid_amount",
	"sponsor_amount",
	"amount_due",
	"amount_paid",
	"cancellation_fee",
)
# What Home adds to the card of a camper while families pay.
MONEY_OF_A_CARD = {"hold_expires_on", "pay_at", "cancelling"}


class StaffMoneyTestCase(EmailTestCase):
	"""Ruth pays for Anna and Ben. Joel is 16 and lives there too, and Micah of 30 has a household of his own."""

	def setUp(self):
		super().setUp()
		self.manager, self.treasurer = make_user("Camp Office"), make_user("Camp Treasurer")
		self.joel = self.add_member("Joel", 16, "Child")
		self.weeks = [
			self.make_week(
				first=first,
				title=title,
				selections=SELECTIONS,
				deposit_amount=100,
				cancellation_fee=50,
				discounts=[{"kind": "Sibling", "amount": 30}, {"kind": "Multi-Session", "amount": 20}],
			)
			for title, first in (("Junior Week", 30), ("Teen Week", 40))
		]
		# The form refuses this price. One from before the camp took payments costs nobody anything either.
		names = [week.name for week in self.weeks]
		frappe.db.set_value("Cmp Session Selection", {"parent": ("in", names), "is_staff": 1}, "price", 250)
		for week in self.weeks:
			frappe.clear_document_cache(week.doctype, week.name)
			week.reload()

	def add_member(self, first_name: str, age: int, role: str):
		person = make_person(first_name, age, primary_email=make_address(), user=make_user("Camp Family"))
		self.household.reload().append("members", {"member": person.name, "household_role": role})
		self.household.save()
		return person.reload()

	def place(self, person, *weeks, selection: str = "Counselor", confirmed=()) -> list:
		names = [week.name for week in weeks]
		with self.set_user(self.manager):
			names = add_staff(person.name, names, selection, make_key(), list(confirmed))
		return [frappe.get_doc("Cmp Registration", name) for name in names]

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def assert_free(self, place) -> None:
		stored = frappe.db.get_value(place.doctype, place.name, AMOUNTS, as_dict=True)
		self.assertEqual({field: value for field, value in stored.items() if value}, {})
		self.assertFalse(place.reload().payment_status or place.hold_expires_on or place.owed_since)
		self.assertFalse(place.sponsor or place.discount_code)
		place.run_method("onload")
		self.assertNotIn("account", place.get("__onload") or {})


class TestThePlace(StaffMoneyTestCase):
	def test_it_costs_nothing_whatever_the_office_does_with_it(self):
		first, second = self.weeks
		for mode in ("Pay at Camp", "Online"):
			with self.subTest(mode):
				take_payments(mode)
				[place] = self.place(self.mother, first)
				self.assertEqual(place.status, "Confirmed")
				self.assert_free(place)
				place.move(second.name)
				self.assert_free(place)
				place.reload().selection = "Cook"
				place.save()
				self.assert_free(place)
				place.cancel("Sick")
				self.assertEqual(place.reload().status, "Cancelled")
				self.assert_free(place)
				place.reinstate()
				self.assertEqual(place.reload().status, "Confirmed")
				self.assert_free(place)
				place.cancel("Sick again")
		self.assertEqual(frappe.db.count("Cmp Payment"), 0)
		self.assertEqual(self.get_totals(), (0, 0))

	def test_who_was_placed_while_camp_was_free_owes_nothing_later(self):
		set_payment_mode("Free")
		[place] = self.place(self.mother, self.weeks[0])
		change_settings(payment_mode="Pay at Camp")
		place.reload().bed_label = "Lodge 2"
		place.save()
		self.assert_free(place)
		self.assertEqual(self.get_totals(), (0, 0))

	def test_camp_finance_cannot_give_it_a_price(self):
		[place] = self.place(self.mother, self.weeks[0])
		with self.set_user(self.treasurer):
			for method, *args in (
				(place.adjust, 20, "For the shirt"),
				(place.award_aid, 20),
				(place.set_sponsor, None, 20),
			):
				with self.subTest(method.__name__):
					self.assertRaisesRegex(frappe.ValidationError, "pays nothing for camp", method, *args)
		self.assert_free(place)

	def test_offer_it_freely_counts_the_campers(self):
		week = self.make_week(selections=SELECTIONS)
		self.place(self.mother, week)
		self.register(week)
		self.assertEqual(self.call(self.manager, week.reload().offer_it_freely), 1)

	def test_a_group_that_pays_does_not_pay_for_its_counselor(self):
		week = self.weeks[0]
		group = make_group(week, 5, leader=self.mother.name, payer="Group Pays")
		self.register(week, group_reservation=group.name)
		before = self.call(self.user, get_groups)[0]["account"]
		[place] = self.place(make_person("Micah", 30), week)
		place.group_reservation = group.name
		place.save()
		self.assert_free(place)
		self.assertEqual(self.call(self.user, get_groups)[0]["account"], before)
		self.assertEqual(before["total"], 300)


class TestTheFamily(StaffMoneyTestCase):
	def read_account(self) -> tuple:
		"""What Ruth reads of the account anywhere, and how the office reads it."""
		home = self.call(self.user, get_home)
		card = next(card for card in home["cards"] if card["registration"] == self.registration.name)
		return (
			self.call(self.user, get_account),
			self.call(self.user, get_camp_statement, "Cmp Household", self.household.name),
			(home["account"], card),
			self.call(self.user, get_pass, self.registration.name)["to_do"],
			self.call(self.treasurer, run, "Camp Household Account", {"household": self.household.name})[
				"result"
			],
			self.get_totals(),
		)

	def test_a_parent_who_is_hired_and_serves_keeps_the_account_as_it_is(self):
		self.registration = self.register(self.weeks[0])
		self.pay(100)
		before = self.read_account()
		grant_camp_access(self.user, STAFF_PROFILE)
		places = self.place(self.mother, *self.weeks)
		self.assertEqual(self.read_account(), before)
		self.assertEqual(before[-1], (200, 0))

		cards = {card["registration"]: card for card in self.call(self.user, get_home)["cards"]}
		self.assertEqual(MONEY_OF_A_CARD - set(cards[self.registration.name]), set())
		for place in places:
			shown = self.call(self.user, get_pass, place.name)
			for card in (cards[place.name], shown):
				self.assertEqual(MONEY_OF_A_CARD & set(card), set())
				self.assertEqual(card["position"], "Counselor")
				self.assertNotIn("/account", cstr(card["to_do"]))
			self.assertRaises(frappe.PermissionError, self.call, self.user, get_placed_order, place.order_key)

		# The reminder still goes to her, about Anna alone.
		with on_day(getdate(add_days(self.weeks[0].start_date, -14))):
			send_balance_reminders()
		[name] = self.get_reminders()
		delivery.deliver(name)
		[reminder] = get_queued(self.address)
		self.assertIn("200.00", reminder["text"])

	def test_her_own_place_makes_nobody_a_sibling_and_no_week_a_second_one(self):
		first, second = self.weeks
		self.place(self.mother, *self.weeks)
		self.place(self.joel, first, confirmed=(UNDER_AGE,))
		quote = self.call(
			self.user, get_quote, {"lines": [make_line(self.anna, first), make_line(self.joel, second)]}
		)
		# Joel is a camper beside Anna, and that alone counts.
		self.assertEqual([line["discount_kind"] for line in quote["lines"]], [None, "Sibling"])
		self.assertEqual(self.register(second, self.joel).discount, 0)

	def test_only_the_week_of_the_camper_has_a_deposit(self):
		first, second = self.weeks
		camper = self.register(first, self.joel)
		[place] = self.place(self.joel, second, confirmed=(UNDER_AGE,))
		self.assertIn(DEPOSIT, [item["kind"] for item in get_items(camper.name)])
		self.assertIn(HEALTH_FORM, [item["kind"] for item in get_items(place.name)])
		self.assertNotIn(DEPOSIT, [item["kind"] for item in get_items(place.name)])
		for user in (self.user, self.joel.user):
			[person] = self.call(user, get_forms)["people"]
			deposits = [item["session_title"] for item in person["items"] if item["kind"] == DEPOSIT]
			self.assertEqual(deposits, ["Junior Week"] if user == self.user else [])

	def test_the_guardians_of_a_junior_counselor_read_nothing_about_money(self):
		self.registration = self.register(self.weeks[0])
		[place] = self.place(self.joel, self.weeks[1], confirmed=(UNDER_AGE,))
		card = next(
			card for card in self.call(self.user, get_home)["cards"] if card["registration"] == place.name
		)
		for shown in (card, self.call(self.user, get_pass, place.name)):
			self.assertEqual(MONEY_OF_A_CARD & set(shown), set())
			self.assertNotIn("/account", cstr(shown["to_do"]))
		self.assertNotIn(self.joel.full_name, cstr(self.read_account()))

		send_order(place.order_key)
		place.cancel("Sick")
		send_change(place.name, "Cancelled")
		placed, ended = get_queued(self.address)
		for email in (placed, ended):
			for word in ("camp-money", "Paid", "Still to pay", "credit", "keeps", "/camp/account"):
				self.assertNotIn(word, email["html"])

	def test_a_camper_who_becomes_staff_leaves_what_was_paid_to_the_household(self):
		week = self.weeks[0]
		camper = self.register(week, self.joel)
		self.pay(300)
		camper.cancel("He serves instead")
		self.assertEqual(self.get_totals(), (0, 250))
		[place] = self.place(self.joel, week, confirmed=(UNDER_AGE,))
		self.assert_free(place)
		self.assertEqual(self.get_totals(), (0, 250))

		# And that pays for his sister.
		sister = self.register(week)
		self.assertEqual(self.get_money(sister, "amount_paid"), (250,))
		place.cancel("Sick")
		send_change(place.name, "Cancelled")
		# Nobody owes more or less because he does not serve now.
		self.assertEqual(self.get_totals(), (50, 0))
		self.assertNotIn("camp-money", get_queued(self.address)[-1]["html"])

	def test_the_reminder_about_money_holds_back_only_the_forms_of_who_got_it(self):
		"""A grown son who serves reads alone about his place, and hears nothing about the account."""
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		frappe.db.delete("Cmp Message", {"send_key": ("like", "forms-%")})
		self.enterContext(patch.object(delivery, "queue", delivery.deliver))
		make_form(title="Travel", needed_for="Every Camper")
		make_form(title="Rules", needed_for="Every Staff Member")
		# The money for this week is due today.
		week = self.make_week(300, 14, selections=SELECTIONS, health_form_needed="Not Needed")
		sam = self.add_member("Sam", 20, "Child")
		self.register(week)
		self.place(sam, week)
		self.place(self.mother, self.weeks[1])
		send_balance_reminders()
		send_forms_reminder()
		self.assertEqual([len(get_queued(address)) for address in (self.address, sam.primary_email)], [1, 1])
		self.assertIn("still to pay", get_queued(self.address)[0]["subject"])


class TestTheTreasurer(StaffMoneyTestCase):
	def test_no_report_counts_or_names_someone_who_serves(self):
		week = self.weeks[0]
		self.register(week)
		self.place(self.mother, week)
		self.place(make_person("Zebulon", 30), week)
		self.pay(100)
		with self.set_user(self.treasurer):
			for report in REPORTS:
				with self.subTest(report):
					self.assertNotIn("Zebulon", cstr(run(report)["result"]))
			[row] = run("Camp Revenue by Session", {"session": week.name})["result"][:1]
			self.assertEqual((row["campers"], row["price"], row["open"]), (1, 300, 200))
			self.assertEqual(get_open_card()["value"], 200)

	def test_the_treasurer_reads_nothing_of_a_check_an_application_or_a_restriction(self):
		"""Joel comes as a camper, and Ruth, who pays for him, serves."""
		words = {"Quaggacheck", "Okapinote", "Zorillaman", "Numbatverdict"}
		week = self.weeks[0]
		change_settings(enable_staff_hiring=1)
		camper = self.register(week, self.joel)
		[place] = self.place(self.mother, week)
		payment = self.pay(100)
		check_type = make_type(type="Quaggacheck").name
		check = make_check(self.mother.name, check_type, "Not Cleared", notes="Okapinote")
		restriction = restrict(self.joel.name, restricted_name="Zorillaman", reason="Numbatverdict")
		application = self.make_application("Okapinote")

		with self.set_user(self.treasurer):
			for kept in (check, application, restriction):
				self.assertFalse(frappe.has_permission(kept.doctype, "read"), kept.doctype)
			answers = [run(report)["result"] for report in REPORTS]
			answers += [card() for card in (get_month_card, get_open_card, get_refunds_card)]
			for document in (camper, place, payment, self.household, self.mother):
				frappe.local.response = frappe._dict(docs=[])
				if frappe.has_permission(document.doctype, "read", doc=document.name):
					getdoc(document.doctype, document.name)
					answers += [document.as_dict() for document in frappe.local.response.docs]
					answers.append(frappe.local.response.docinfo)
			text = frappe.as_json(answers)
		self.assertIn(camper.name, text)
		self.assertEqual({word for word in words if word in text}, set())

	def make_application(self, words: str) -> CmpFormResponse:
		form = frappe.get_doc(
			{
				"doctype": "Cmp Question Set",
				"title": "To Serve",
				"kind": APPLICATION,
				"is_active": 1,
				"questions": [{"label": "Why?", "question_type": "Small Text"}],
			}
		).insert()
		application = frappe.get_doc(
			{
				"doctype": "Cmp Form Response",
				"question_set": form.name,
				"person": self.mother.name,
				"first_name": "Ruth",
				"last_name": "Testfamily",
				"email": self.address,
				"stage": "Interview",
				"answers": [{"question": form.questions[0].fieldname, "answer": words}],
			}
		)
		application.flags.set_by_code = True
		return application.insert(ignore_permissions=True)
