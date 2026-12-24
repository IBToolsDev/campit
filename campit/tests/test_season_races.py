# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Two people of the office who copy one season at the same moment, and a copy that fails halfway.

These tests store real records and delete them at the end.
"""

from functools import partial

import frappe
from frappe.utils import add_days

from campit.cmp_camp.copy_season import copy_season
from campit.setup.sample_data import delete_documents
from campit.tests.test_order_races import RaceTestCase, run_at_once


class TestSeasonRaces(RaceTestCase):
	"""Two camp weeks in a season that no other camp week of the site is in."""

	def setUp(self):
		super().setUp()
		self.weeks = [
			self.make_session(start_date=day, end_date=add_days(day, 5), selections=[{"selection": "Camper"}])
			for day in ("2071-07-05", "2071-07-12")
		]

	def delete_all(self):
		frappe.db.rollback()
		copies = {"copied_from": ("in", self.sessions)}
		self.sessions += frappe.get_all("Cmp Session", filters=copies, pluck="name")
		super().delete_all()

	def copy_at_once(self, count: int, is_strict: bool) -> list:
		frappe.db.commit()
		names = [week.name for week in self.weeks]
		tap = partial(copy_season, "2071-07-05", names, "2072-07-03")
		answers = run_at_once(*[tap] * count, is_strict=is_strict)
		frappe.db.rollback()
		return answers

	def count_copies(self) -> int:
		return frappe.db.count("Cmp Session", {"copied_from": ("in", self.sessions)})

	def test_two_taps_at_once_make_one_set(self):
		def test(is_strict: bool):
			delete_documents("Cmp Session", {"copied_from": ("in", self.sessions)})
			first, second = self.copy_at_once(2, is_strict)
			self.assertEqual(first, second)
			self.assertEqual((len(first), self.count_copies()), (2, 2))

		self.run_in_each_mode(test)

	def test_one_bad_camp_week_leaves_none(self):
		selection = {"parent": self.weeks[1].name, "selection": "Camper"}
		frappe.db.set_value("Cmp Session Selection", selection, "selection", None)
		title = self.weeks[1].title
		[refusal] = self.copy_at_once(1, True)
		self.assertIsInstance(refusal, frappe.ValidationError)
		self.assertIn(title, str(refusal))
		self.assertIn("Selection", str(refusal))
		self.assertEqual(self.count_copies(), 0)
