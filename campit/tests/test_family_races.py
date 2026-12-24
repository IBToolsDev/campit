# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family that changes its household from two phones at the same moment.

These tests store real records and delete them at the end.
"""

from collections.abc import Callable
from functools import partial

import frappe
from frappe.utils import add_years, nowdate

from campit.cmp_camp.staff import add_staff
from campit.family import add_person, save_household, save_person
from campit.tests.people import make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once
from campit.tests.test_orders import make_key


class TestFamilyRaces(RaceTestCase):
	def setUp(self):
		super().setUp()
		self.user, [self.ben] = self.make_family("Ben")
		self.ben.reload().update({"gender": "Male"}).save()
		self.home = self.households[0]

	def change_at_once(self, *changes: Callable, is_strict: bool = False) -> list:
		"""What the family gets for each of *changes* when all are sent at once."""

		def change(call: Callable):
			frappe.set_user(self.user)
			if not is_strict:
				# A request reads nothing before its method. In strict mode an earlier read is an error of the
				# database, after which the method starts over.
				frappe.db.rollback()
			return call()

		frappe.db.commit()
		answers = run_at_once(*(partial(change, call) for call in changes), is_strict=is_strict)
		frappe.db.rollback()
		self.people += frappe.get_all("Cmp Person", filters={"family": self.home}, pluck="name")
		return answers

	def get_children(self) -> list[str]:
		filters = {"family": self.home, "life_stage": "Child"}
		return frappe.get_all("Cmp Person", filters=filters, pluck="first_name", order_by="first_name")

	def test_two_children_who_are_added_at_once_are_both_in_the_household(self):
		child = {"last_name": "Testfamily", "birth_date": "2018-04-05", "gender": "Female"}
		for is_strict, names in ((False, ("Cora", "Dina")), (True, ("Elsa", "Fern"))):
			with self.subTest(is_strict=is_strict):
				calls = [partial(add_person, name, **child) for name in names]
				answers = self.change_at_once(*calls, is_strict=is_strict)
				self.assertEqual([answer["first_name"] for answer in answers], list(names))
		self.assertEqual(self.get_children(), ["Ben", "Cora", "Dina", "Elsa", "Fern"])

	def test_three_taps_add_one_child(self):
		tap = partial(add_person, "Cora", "Testfamily", birth_date="2018-04-05", gender="Female")
		first, *others = self.change_at_once(tap, tap, tap)

		self.assertEqual(others, [first, first])
		self.assertEqual(self.get_children(), ["Ben", "Cora"])

	def test_two_parents_keep_what_the_other_changed(self):
		for is_strict in (False, True):
			with self.subTest(is_strict=is_strict):
				name, city = ("Benny", "Oak Hill") if is_strict else ("Benno", "Pine Hollow")
				answers = self.change_at_once(
					partial(save_person, self.ben.name, nickname=name),
					partial(save_person, self.ben.name, graduation_year=2037 + is_strict),
					partial(save_household, city=city),
					partial(save_household, address_line1=f"{city} Road"),
					is_strict=is_strict,
				)
				self.assertFalse([answer for answer in answers if isinstance(answer, Exception)])
				self.assertEqual(
					frappe.db.get_value("Cmp Person", self.ben.name, ["nickname", "graduation_year"]),
					(name, 2037 + is_strict),
				)
				self.assertEqual(
					frappe.db.get_value("Cmp Household", self.home, ["city", "address_line1"]),
					(city, f"{city} Road"),
				)

	def test_nobody_adds_the_birth_date_of_a_child_while_the_office_places_them(self):
		"""The office ticks that someone is under age, so it must have read it."""
		week = self.make_session(selections=[{"selection": "Counselor", "is_staff": 1}])
		sixteen = str(add_years(nowdate(), -16))

		def request(user: str, method: Callable, *args, **kwargs):
			frappe.set_user(user)
			# See change_at_once.
			frappe.db.rollback()
			return method(*args, **kwargs)

		for is_strict in (False, True, False, True):
			user = make_user("Camp Family")
			micah = make_person("Micah", user=user).name
			self.users.append(user)
			self.people.append(micah)
			frappe.db.commit()
			answers = run_at_once(
				partial(
					request,
					"Administrator",
					add_staff,
					micah,
					[week.name],
					"Counselor",
					make_key(),
					confirmed=[],
				),
				partial(request, user, save_person, micah, birth_date=sixteen),
				is_strict=is_strict,
			)
			frappe.db.rollback()
			with self.subTest(is_strict=is_strict):
				[refusal] = [answer for answer in answers if isinstance(answer, Exception)]
				self.assertIsInstance(refusal, frappe.ValidationError)
				is_placed = bool(frappe.db.exists("Cmp Registration", {"attendee": micah}))
				is_child = bool(frappe.db.get_value("Cmp Person", micah, "birth_date"))
				self.assertNotEqual(is_placed, is_child)
