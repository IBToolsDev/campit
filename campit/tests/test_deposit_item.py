# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The deposit in the list of what a camper still needs: whom it shows to, until when, and that it is no form."""

import frappe
from frappe.utils import getdate

from campit.cmp_camp.audiences import get_unready
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.numbers import get_missing_card
from campit.cmp_camp.readiness import get_items, get_missing
from campit.cmp_camp.report.camp_forms_status.camp_forms_status import execute as get_forms_status
from campit.cmp_camp.report.camp_missing_items.camp_missing_items import execute as get_missing_items
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_readiness import get_onload
from campit.forms_page import get_forms
from campit.groups import get_groups
from campit.home import get_home, get_pass
from campit.tests.money import take_payments
from campit.tests.people import make_person, make_user
from campit.tests.test_family_money import FamilyMoneyTestCase
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_orders import make_key

PAY_DEPOSIT = {"label": "Pay the deposit", "route": "/account"}


class DepositTestCase(FamilyMoneyTestCase):
	"""Anna goes to a camp week that costs 300, with a deposit of 50 and one form."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		self.week = self.make_week(300, 60, deposit_amount=50, health_form_needed="Not Needed")
		self.form = make_form(title="Travel", needed_for="Every Camper")
		self.registration = self.register(self.week)

	def get_deposits(self, registration=None) -> list[dict]:
		items = get_items((registration or self.registration).name)
		return [item for item in items if item["kind"] == "Deposit"]

	def read(self, user: str | None = None) -> dict[str, dict[str, tuple]]:
		"""{person: {label: (state, opens)}} of the Forms screen of *user*."""
		return {
			row["person"]: {item["label"]: (item["state"], item["opens"]) for item in row["items"]}
			for row in self.call(get_forms, user=user)["people"]
		}

	def join_household(self, first_name: str, age: int, role: str, **values):
		person = make_person(first_name, age, **values)
		member = {"member": person.name, "household_role": role, "is_guardian": role == ADULT}
		self.household.reload().append("members", member)
		self.household.save()
		return person


class TestDepositItem(DepositTestCase):
	def test_it_is_open_until_the_deposit_is_paid(self):
		[item] = self.get_deposits()
		self.assertEqual(
			(item["label"], item["state"], item["opens"], item["due_on"], item["blocks_check_in"]),
			("Deposit", "Missing", "account", getdate(), False),
		)
		self.pay(49)
		self.assertEqual(self.get_deposits()[0]["state"], "Missing")
		self.pay(1)
		self.assertEqual(self.get_deposits()[0]["state"], "Done")
		self.pay(250)
		self.assertEqual(self.get_deposits()[0]["state"], "Done")

	def test_there_is_none_without_a_deposit_or_a_price_or_a_place_and_in_a_free_camp(self):
		later = self.register(self.make_week(300, 90))
		gift = self.register(self.make_week(0, 120, deposit_amount=50))
		self.assertEqual((self.get_deposits(later), self.get_deposits(gift)), ([], []))
		set_payment_mode("Free")
		self.assertEqual(self.get_deposits(), [])
		self.assertNotIn("Deposit", str(self.read()))
		set_payment_mode("Pay at Camp")
		self.assertTrue(self.get_deposits())
		self.registration.reload().cancel("Sick")
		self.assertEqual(self.get_deposits(), [])

	def test_a_lower_price_than_the_deposit_is_all_there_is_to_pay(self):
		cheap = self.register(self.make_week(20, 90, deposit_amount=50))
		self.pay(70)
		self.assertEqual(self.get_deposits(cheap)[0]["state"], "Done")


class TestWhoReadsIt(DepositTestCase):
	def test_only_who_sees_the_account_reads_it(self):
		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.anna.name, "user", own)
		aunt = self.join_household("Eva", 35, "Other Adult", user=make_user("Camp Family"))
		self.register(self.week, aunt)
		self.assertEqual(
			self.read()[self.anna.name], {"Travel": ("Missing", "form"), "Deposit": ("Missing", "account")}
		)
		for user, person in ((own, self.anna.name), (aunt.user, aunt.name)):
			with self.subTest(person):
				self.assertEqual(list(self.read(user)[person]), ["Travel"])
				self.assertNotIn("eposit", frappe.as_json(self.call(get_home, user=user)))

	def test_a_parent_who_is_kept_from_one_child_reads_it_of_no_child(self):
		dan = self.join_household("Dan", 41, ADULT, user=make_user("Camp Family"))
		self.register(self.week, self.ben)
		self.assertIn("Deposit", self.read(dan.user)[self.ben.name])
		restrict(self.anna.name, dan.name)
		self.assertEqual(
			{name: list(items) for name, items in self.read(dan.user).items()}, {self.ben.name: ["Travel"]}
		)

	def test_a_parent_pays_for_a_grown_child_who_signs_alone(self):
		emma = self.join_household("Emma", 18, CHILD, user=make_user("Camp Family"))
		self.register(self.week, emma)
		self.assertEqual(
			self.read()[emma.name], {"Travel": ("Missing", None), "Deposit": ("Missing", "account")}
		)
		self.assertEqual(self.read(emma.user)[emma.name], {"Travel": ("Missing", "form")})

	def test_the_other_home_of_a_child_reads_nothing_of_it(self):
		"""Anna's father has her in his household, and she goes to camp from here."""
		self.join_household("Dan", 41, ADULT)
		frappe.db.set_value("Cmp Registration", self.registration.name, "household", None)
		self.assertNotIn("Deposit", str(self.read()))


class TestWhereItIsNoForm(DepositTestCase):
	def test_the_summary_the_group_leader_and_the_number_leave_it_out(self):
		church = make_group(self.week, 2, leader=self.mother.name)
		self.registration.reload().update({"group_reservation": church.name}).save()
		summary = ("forms_status", "missing_items")
		self.assertEqual(self.get_money(self.registration, *summary), ("Missing", "Travel"))
		self.form.update({"is_active": 0}).save()
		self.registration.reload().save()
		self.assertTrue(self.get_deposits())
		self.assertEqual(get_missing(self.registration.name), [])
		self.assertEqual(self.get_money(self.registration, *summary), ("Complete", None))
		[group] = self.call(get_groups)
		self.assertEqual(
			[(camper["has_all_forms"], camper["missing_items"]) for camper in group["campers"]], [(True, [])]
		)
		filters = get_missing_card()["route_options"]
		self.assertNotIn(
			self.registration.name, frappe.get_all("Cmp Registration", filters=filters, pluck="name")
		)
		# And nobody writes to a family about forms because of money.
		self.assertEqual(get_unready(self.week.name), [])

	def test_home_counts_the_forms_and_the_pass_asks_for_both(self):
		forms = {"label": "Forms to do: 1", "route": "/forms"}
		self.assertEqual(self.get_card(self.registration)["to_do"], [forms])
		self.assertTrue(self.call(get_home)["account"]["is_deposit"])
		self.assertEqual(self.call(get_pass, self.registration.name)["to_do"], [forms, PAY_DEPOSIT])
		self.pay(50)
		self.assertEqual(self.call(get_pass, self.registration.name)["to_do"], [forms])

	def test_the_pass_of_a_held_place_leads_whoever_pays_to_the_payment(self):
		take_payments("Online")
		aunt = self.join_household("Eva", 35, "Other Adult", user=make_user("Camp Family"))
		own, key = make_user("Camp Family"), make_key()
		frappe.db.set_value("Cmp Person", self.ben.name, "user", own)
		held = self.register(self.week, self.ben)
		hers = self.register(self.week, aunt, person=aunt.name, order_key=key)
		self.assertEqual((held.status, hers.status), ("Pending", "Pending"))
		for user, registration, routes in (
			(self.user, held, ["/account"]),
			(aunt.user, hers, [f"/register/done?order={key}"]),
			(own, held, []),
		):
			with self.subTest(user):
				jobs = self.call(get_pass, registration.name, user=user)["to_do"]
				self.assertEqual(
					[(job["label"], job["route"]) for job in jobs], [("Pay now", route) for route in routes]
				)

	def test_the_office_reads_it_and_an_adult_needs_no_account_for_it(self):
		adult = self.register(self.week, make_person("Lee", 40))
		self.form.update({"is_active": 0}).save()
		onload = get_onload(adult.name)
		self.assertEqual([item["kind"] for item in onload["items"]], ["Deposit"])
		self.assertFalse(onload["needs_account"])

		self.pay(50)
		filters = {"session": self.week.name}
		self.assertEqual([row["attendee"] for row in get_missing_items(filters)[1]], [adult.attendee])
		[row] = get_forms_status(filters)[1]
		self.assertEqual((row["item"], row["needed"], row["done"], row["missing"]), ("Deposit", 2, 1, 1))
