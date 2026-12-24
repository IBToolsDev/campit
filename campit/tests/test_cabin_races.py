# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A counselor who taps twice, and two counselors who report at the same moment.

These tests store real records and delete them at the end.
"""

from collections.abc import Callable
from functools import partial
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from campit.cabin_life import report_missing, save_swim_level
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_staff.clearance import get_required_types
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import CHECK, make_check
from campit.cmp_staff.test_duty import SELECTIONS
from campit.decisions import DECISION, record_decision
from campit.incidents import INCIDENT, report_incident
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once
from campit.tests.test_orders import make_key


class TestCabinRaces(RaceTestCase):
	def setUp(self):
		super().setUp()
		self.tell = self.enterContext(patch("campit.cmp_camp.alarms.tell"))
		dates = {"start_date": add_days(nowdate(), -1), "end_date": add_days(nowdate(), 3)}
		self.week = self.make_session(session_type="Resident Week", selections=SELECTIONS, **dates)
		self.cabin = make_cabin().name
		self.had_decisions = frappe.db.get_single_value("Cmp Settings", "enable_decisions")
		frappe.db.set_single_value("Cmp Settings", "enable_decisions", 1)
		frappe.clear_document_cache("Cmp Settings")
		self.counselors = [self.make_counselor(name) for name in ("Micah", "Lois")]
		[anna] = self.make_people("Anna")
		self.anna = make_registration(self.week, anna, override_reason="The director said yes")
		self.anna.db_set("cabin", self.cabin)

	def delete_all(self):
		frappe.db.rollback()
		delete_documents(DECISION, {"event": ("in", self.sessions)})
		delete_documents(INCIDENT, {"event": ("in", self.sessions)})
		delete_documents(CHECK, {"person": ("in", self.people)})
		# The next step begins with a rollback.
		frappe.db.commit()
		super().delete_all()
		delete_documents("Cmp Cabin", {"name": self.cabin})
		frappe.db.set_single_value("Cmp Settings", "enable_decisions", self.had_decisions)
		frappe.db.commit()
		frappe.clear_document_cache("Cmp Settings")

	def make_counselor(self, name: str) -> str:
		user = make_user("Camp Family")
		person = make_person(name, 25, user=user)
		self.users.append(user)
		self.people.append(person.name)
		for check_type in get_required_types("Counselor"):
			make_check(person.name, check_type.name, days=-1)
		make_registration(self.week, person, selection="Counselor").db_set("cabin", self.cabin)
		return user

	def tap(self, *taps: tuple[str, Callable], is_strict: bool) -> None:
		"""Send each (user, call) at once. None of them reads that something went wrong."""

		def send(user: str, call: Callable):
			frappe.set_user(user)
			return call()

		frappe.db.commit()
		answers = run_at_once(*(partial(send, *tap) for tap in taps), is_strict=is_strict)
		frappe.db.rollback()
		self.assertEqual(answers, [None] * len(taps))

	def test_three_taps_on_report_missing_store_one_and_tell_once(self):
		def check(is_strict: bool):
			before = frappe.db.count(INCIDENT)
			self.tell.reset_mock()
			call = partial(report_missing, [self.anna.name], make_key())
			self.tap(*[(self.counselors[0], call)] * 3, is_strict=is_strict)
			self.assertEqual(frappe.db.count(INCIDENT), before + 1)
			self.assertEqual(self.tell.call_count, 1)

		self.run_in_each_mode(check)

	def test_two_counselors_report_at_once_and_both_are_stored(self):
		def check(is_strict: bool):
			before = frappe.db.count(INCIDENT)
			values = {"incident_type": "Injury", "severity": "Urgent", "narrative": "Fell"}
			people = [{"registration": self.anna.name}]
			taps = [
				(user, partial(report_incident, values, people, make_key())) for user in self.counselors * 2
			]
			self.tap(*taps, is_strict=is_strict)
			self.assertEqual(frappe.db.count(INCIDENT), before + 4)

		self.run_in_each_mode(check)

	def test_two_taps_write_down_one_decision_and_one_swim_level(self):
		def check(is_strict: bool):
			before = frappe.db.count(DECISION)
			call = partial(record_decision, self.anna.name, "Salvation", None, make_key())
			self.tap(*[(self.counselors[0], call)] * 2, is_strict=is_strict)
			self.assertEqual(frappe.db.count(DECISION), before + 1)

			taps = [
				(user, partial(save_swim_level, self.anna.name, level))
				for user, level in zip(self.counselors, ("Beginner", "Swimmer"), strict=True)
			]
			self.tap(*taps, is_strict=is_strict)
			self.assertIn(self.anna.reload().swim_level, ("Beginner", "Swimmer"))

		self.run_in_each_mode(check)
