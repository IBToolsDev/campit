# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Two people of the office who put campers into the cabins at the same moment.

These tests store real records and delete them at the end.
"""

from functools import partial

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.cabins import place
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.pickup import RESTRICTION
from campit.cmp_camp.test_pickup import restrict
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once


class TestBedRaces(RaceTestCase):
	def setUp(self):
		super().setUp()
		self.cabins = []
		self.users = [make_user("Camp Office"), make_user("Camp Office")]

	def delete_all(self):
		frappe.db.rollback()
		names = frappe.get_all(RESTRICTION, filters={"child": ("in", self.people)}, pluck="name")
		# The camp managers hear of a restriction on somebody who works at camp.
		delete_documents("Notification Log", {"document_type": RESTRICTION, "document_name": ("in", names)})
		delete_documents(RESTRICTION, {"name": ("in", names)})
		frappe.db.commit()
		super().delete_all()
		delete_documents("Cmp Cabin", {"name": ("in", self.cabins)})
		frappe.db.commit()

	def make_cabin(self, **values) -> str:
		self.cabins.append(make_cabin(**values).name)
		return self.cabins[-1]

	def place_at_once(self, *moves: tuple, is_strict: bool) -> list[str | None]:
		"""Why each (camp week, registration, cabin) was refused, or None, when two people do one of them each."""

		def move(user: str, session: str, registration: str, cabin: str) -> str | None:
			frappe.set_user(user)
			result = place(session, {registration: None}, cabin)
			return result["refused"][0]["why"] if result["refused"] else None

		frappe.db.commit()
		calls = [partial(move, user, *values) for user, values in zip(self.users, moves, strict=True)]
		results = run_at_once(*calls, is_strict=is_strict)
		frappe.db.rollback()
		return results

	def test_the_last_bed_goes_to_one_of_two(self):
		"""Within one camp week, and with two on the same days."""

		def take(is_strict: bool):
			days = {"start_date": add_days(nowdate(), 30), "end_date": add_days(nowdate(), 35)}
			first, second = self.make_session(**days), self.make_session(**days)
			for weeks in ((first, first), (first, second)):
				cabin = self.make_cabin(capacity=1)
				campers = [
					make_registration(week, person)
					for week, person in zip(weeks, self.make_people("Anna", "Clara"), strict=True)
				]
				moves = [(row.event, row.name, cabin) for row in campers]
				with self.subTest(weeks=len(set(weeks))):
					results = self.place_at_once(*moves, is_strict=is_strict)
					self.assertCountEqual(results, [None, f"{cabin} is full."])
					self.assertEqual(frappe.db.count("Cmp Registration", {"cabin": cabin}), 1)

		self.run_in_each_mode(take)

	def test_one_camper_goes_into_one_of_two_cabins(self):
		def move(is_strict: bool):
			camper = make_registration(self.make_session(), self.make_people("Anna")[0])
			moves = [(camper.event, camper.name, self.make_cabin()) for _number in range(2)]
			results = self.place_at_once(*moves, is_strict=is_strict)
			self.assertCountEqual(results, [None, "Someone else has just moved them."])
			self.assertEqual(camper.reload().cabin, moves[results.index(None)][2])

		self.run_in_each_mode(move)

	def test_a_child_and_a_restricted_adult_never_both_get_in(self):
		def share(is_strict: bool):
			week = self.make_session(
				selections=[{"selection": "Camper"}, {"selection": "Cook", "is_staff": 1}]
			)
			[ben], dan = self.make_people("Ben"), make_person("Dan", 40)
			self.people.append(dan.name)
			restrict(ben.name, dan.name)
			cabin = self.make_cabin()
			rows = [make_registration(week, ben), make_registration(week, dan, selection="Cook")]
			results = self.place_at_once(*((week.name, row.name, cabin) for row in rows), is_strict=is_strict)
			self.assertEqual(results.count(None), 1, results)
			self.assertEqual(frappe.db.count("Cmp Registration", {"cabin": cabin}), 1)

		self.run_in_each_mode(share)
