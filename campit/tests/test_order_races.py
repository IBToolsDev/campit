# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Several requests for the same places at the same moment, each with its own connection to the database.

These tests store real records and delete them at the end.
"""

import threading
from collections.abc import Callable
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_person


def run_at_once(*calls: Callable) -> list:
	"""Run each of *calls* like a request of its own, all at once. Returns what each gave, or its exception."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	start = threading.Barrier(len(calls), timeout=30)
	results = [None] * len(calls)

	def run(number: int, call: Callable):
		frappe.init(site, sites_path=sites_path)
		frappe.connect()
		try:
			# From here on a plain read answers from before the others stored anything.
			frappe.db.get_value("Cmp Registration", {}, "name")
			start.wait()
			results[number] = call()
			frappe.db.commit()
		except Exception as error:
			results[number] = error
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=run, args=arguments) for arguments in enumerate(calls)]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join(timeout=60)
	return results


class RaceTestCase(IntegrationTestCase):
	def setUp(self):
		# The messages of these orders would go to a queue that outlives the test.
		self.enqueue = self.enterContext(patch.object(frappe, "enqueue"))
		self.sessions, self.people = [], []
		self.addCleanup(self.delete_all)

	def delete_all(self):
		frappe.db.rollback()
		delete_documents("Cmp Registration", {"event": ("in", self.sessions)})
		delete_documents("Cmp Session", {"name": ("in", self.sessions)})
		delete_documents("Cmp Person", {"name": ("in", self.people)})
		frappe.db.commit()

	def make_session(self, **values):
		session = make_open_session(**values)
		self.sessions.append(session.name)
		return session

	def make_people(self, *first_names: str) -> list:
		people = [make_person(first_name, 10) for first_name in first_names]
		self.people += [person.name for person in people]
		return people

	def register_at_once(self, *registrations: tuple) -> list:
		"""The status that each (session, person, values) gets, or its refusal, when all are made at once."""
		frappe.db.commit()
		return run_at_once(
			*(
				lambda session=session, person=person, values=values: make_registration(
					session, person, **values
				).status
				for session, person, values in registrations
			)
		)

	def assert_one_refused(self, results: list, words: str):
		refusals = [result for result in results if result != "Confirmed"]
		self.assertEqual(len(refusals), len(results) - 1, results)
		for refusal in refusals:
			self.assertIsInstance(refusal, frappe.ValidationError)
			self.assertIn(words, str(refusal))


class TestLastPlace(RaceTestCase):
	def test_the_last_place_goes_to_one_and_the_other_waits(self):
		session = self.make_session(capacity=1)
		statuses = self.register_at_once(
			*((session, person, {}) for person in self.make_people("Anna", "Ben"))
		)
		self.assertCountEqual(statuses, ["Confirmed", "Waitlisted"])

	def test_the_last_before_care_place_goes_to_one_and_the_other_is_refused(self):
		session = self.make_session(items=[{"item": "Before Care", "is_limited": 1, "quantity_needed": 1}])
		care = {"items": [{"item": "Before Care", "my_quantity": 1}]}
		results = self.register_at_once(
			*((session, person, care) for person in self.make_people("Anna", "Ben"))
		)
		self.assert_one_refused(results, "Before Care")

	def test_a_camper_is_registered_for_one_of_two_camp_weeks_on_the_same_days(self):
		[anna] = self.make_people("Anna")
		sessions = [self.make_session(), self.make_session()]
		self.assert_one_refused(
			self.register_at_once(*((session, anna, {}) for session in sessions)), "another camp week"
		)
