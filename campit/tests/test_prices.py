# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The prices that a family reads before it registers, on the public pages and in the web app."""

from unittest.mock import patch

import frappe

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.public_sessions import get_list, get_page
from campit.register import get_register
from campit.tests.money import MoneyTestCase
from campit.tests.test_navigation import set_payment_mode
from campit.web_app import get_boot

BOTH = [{"selection": "Adult", "price": 200}, {"selection": "Child", "price": 120}]
CARE = {"item": "Before Care", "price": 20}
STAFF = {"selection": "Cook", "is_staff": 1, "price": 0}


class TestPrices(MoneyTestCase):
	def read(self, method, **kwargs) -> dict:
		with self.set_user(self.user):
			return method(**kwargs)

	def get_week(self, week) -> dict:
		return next(row for row in self.read(get_register)["sessions"] if row["name"] == week.name)

	def test_register_shows_the_price_of_each_choice(self):
		week = self.make_week(selections=[*BOTH, STAFF], items=[CARE])
		shown = self.get_week(week)
		self.assertEqual([row["price"] for row in shown["selections"]], [200, 120])
		self.assertEqual([row["price"] for row in shown["items"]], [20])

	def test_a_freely_given_week_costs_nothing(self):
		week = self.make_week(300, items=[CARE], discounts=[{"kind": "Freely Given", "percent": 100}])
		shown = self.get_week(week)
		self.assertEqual((shown["selections"][0]["price"], shown["items"][0]["price"]), (0, 0))
		self.assertEqual(get_page(week.name)["price"], "Free")

	def test_the_public_pages_show_the_lowest_price(self):
		week = self.make_week(selections=[*BOTH, STAFF], items=[CARE, {"item": "Boat Trip"}])
		page = get_page(week.name)
		self.assertEqual(page["price"], "From $120.00")
		self.assertEqual([row["price"] for row in page["selections"]], ["$200.00", "$120.00"])
		self.assertEqual([row["price"] for row in page["extras"]], ["$20.00", None])
		shown = {row["address"]: row["price"] for _month, rows in get_list() for row in rows}
		self.assertEqual(shown[page["address"]], "From $120.00")
		self.assertEqual(get_page(self.make_week(300, 40).name)["price"], "$300.00")
		self.assertEqual(get_page(self.make_week(0, 50).name)["price"], "Free")

	def test_a_price_is_written_in_the_language_of_the_reader(self):
		week = self.make_week(1300)
		with patch.object(frappe.local, "lang", "de"):
			self.assertEqual(get_page(week.name)["price"], "1.300,00\xa0$")

	def test_the_families_of_a_group_read_who_pays(self):
		week = self.make_week(300)
		group = make_group(week, 2, payer="Group Pays")
		self.assertTrue(self.read(get_register, join_code=group.join_code)["group"]["pays"])
		found = frappe._dict(name=group.name, join_code=group.join_code)
		self.assertTrue(get_page(week.name, found)["group_pays"])
		pays_itself = make_group(week, 2)
		self.assertFalse(self.read(get_register, join_code=pays_itself.join_code)["group"]["pays"])

	def test_a_free_camp_shows_no_price(self):
		week = self.make_week(300, items=[CARE])
		group = make_group(week, 2, payer="Group Pays")
		set_payment_mode("Free")
		shown = self.get_week(week)
		self.assertEqual(set(shown["selections"][0]), {"selection", "description"})
		self.assertEqual(set(shown["items"][0]), {"item", "description", "is_limited", "left"})
		self.assertNotIn("pays", self.read(get_register, join_code=group.join_code)["group"])
		page = get_page(week.name)
		self.assertIsNone(page["price"])
		self.assertIsNone(page["selections"][0]["price"])
		self.assertNotIn("currency", self.read(get_boot)["campit"])
