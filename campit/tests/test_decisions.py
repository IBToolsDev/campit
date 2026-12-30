# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Decisions about faith: a counselor writes down those of their own campers and reads no others."""

import frappe
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.query_report import run
from frappe.utils import getdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.cmp_staff.test_duty import NOT_OPEN
from campit.decisions import get_decisions, record_decision
from campit.tests.clock import at
from campit.tests.people import make_person, make_user
from campit.tests.reads import REFUSED, answer, get_reads
from campit.tests.test_orders import make_key
from campit.tests.test_staff_app import NOT_FOUND, StaffAppTestCase

DECISION = "Cmp Decision"
FACT = "Wants to read the Gospel of John"


class DecisionTestCase(StaffAppTestCase):
	def setUp(self):
		super().setUp()
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		frappe.db.delete(DECISION)
		self.set_switch("enable_decisions", 1)
		self.counselor = self.users[COUNSELOR]

	def record(self, registration=None, user: str | None = None, key: str | None = None, **values) -> None:
		values = {"decision_type": "Salvation", "notes": FACT, **values}
		registration = (registration or self.anna).name
		self.call(user or self.counselor, record_decision, registration, send_key=key or make_key(), **values)


class TestDecisions(DecisionTestCase):
	def test_only_a_counselor_for_their_own_campers(self):
		self.assert_only(COUNSELOR, get_decisions)
		self.assert_only(COUNSELOR, record_decision, self.anna.name, "Salvation", None, make_key())
		self.assert_refused(
			self.counselor, NOT_FOUND, record_decision, self.ben.name, "Salvation", None, make_key()
		)
		self.assertRaises(frappe.ValidationError, self.record, decision_type="Soccer")

	def test_what_a_decision_keeps(self):
		self.record()
		decision = frappe.get_last_doc(DECISION)
		self.assertEqual(
			(decision.person, decision.event, decision.registration, decision.counselor),
			(self.anna.attendee, self.week.name, self.anna.name, self.people[COUNSELOR].name),
		)
		self.assertEqual((decision.decided_on, decision.follow_up_status), (getdate(), "Not Started"))
		[row] = self.call(self.counselor, get_decisions)
		self.assertEqual(
			row,
			{
				"registration": self.anna.name,
				"decision_type": "Salvation",
				"decided_on": getdate(),
				"notes": FACT,
			},
		)

	def test_a_counselor_reads_no_decision_of_another(self):
		friend = make_person("Lois", 25)
		user = self.give_login(friend, "Camp Family")
		make_check(friend.name, self.check_type, days=-30)
		place = make_registration(self.week, friend, selection="Counselor")
		place.db_set("cabin", self.cabin)
		self.record(user=user)
		self.assertEqual(len(self.call(user, get_decisions)), 1)
		self.assertEqual(self.call(self.counselor, get_decisions), [], "Not even of the same camper")

	def test_the_camp_week_ends_it_and_a_restriction_too(self):
		self.record()
		with at(f"{self.week.end_date} 23:59"):
			self.assertEqual(len(self.call(self.counselor, get_decisions)), 1)
		with at(f"{self.day(5)} 00:01"):
			self.assert_refused(self.counselor, NOT_OPEN, get_decisions)
		restrict(self.anna.attendee, self.people[COUNSELOR].name)
		self.assertEqual(self.call(self.counselor, get_decisions), [])

	def test_with_the_switch_off_both_methods_are_gone(self):
		self.record()
		self.set_switch("enable_decisions", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "does not write down decisions"):
			self.record()
		with self.assertRaisesRegex(frappe.ValidationError, "does not write down decisions"):
			self.call(self.counselor, get_decisions)
		self.assertEqual(frappe.db.count(DECISION), 1, "What is there stays")

	def test_a_second_tap_stores_one(self):
		key = make_key()
		self.record(key=key)
		self.record(key=key)
		self.assertEqual(frappe.db.count(DECISION), 1)

	def test_the_office_alone_reads_it_in_frappe(self):
		self.record()
		decision = frappe.get_last_doc(DECISION)
		reads = get_reads(DECISION, decision.name, "notes", self.anna.attendee)
		with self.set_user(self.users[DIRECTOR]):
			self.assertIn(FACT, answer(reads["form"]))
			self.assertNotIn(decision.name, answer(lambda: get_linked("Cmp Person", self.anna.attendee)))
		others = {
			**self.users,
			"Camp Finance": make_user("Camp Treasurer"),
			"parent": make_user("Camp Family"),
		}
		others.pop(DIRECTOR)
		for who, user in others.items():
			for way, read in reads.items():
				with self.subTest(who=who, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, read)


class TestReport(DecisionTestCase):
	def run_report(self, **filters) -> dict:
		return self.call(self.users[DIRECTOR], run, "Camp Decisions", filters=filters)

	def test_the_numbers_of_each_camp_week_and_the_list(self):
		for kind in ("Salvation", "Salvation", "Baptism Request"):
			self.record(decision_type=kind)
		[row, total] = self.run_report()["result"]
		self.assertEqual(
			(row["event"], row["salvation"], row["baptism_request"], row["rededication"], row["decisions"]),
			(self.week.name, 2, 1, 0, 3),
		)
		self.assertEqual(total[-1], 3)

		report = self.run_report(show="List", session=self.week.name)
		self.assertEqual(len(report["result"]), 3, "Without a total row")
		row = report["result"][0]
		self.assertEqual(
			(row["_person_link_title"], row["decision_type"]), ("Anna Testfamily", "Baptism Request")
		)
		self.assertNotIn(FACT, frappe.as_json(report))
		self.assertEqual(self.run_report(show="List", session="CSES-0")["result"], [])

	def test_with_the_switch_off_the_report_is_gone(self):
		self.record()
		self.set_switch("enable_decisions", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "does not write down decisions"):
			self.run_report()

	def test_only_a_camp_manager_opens_it(self):
		for job in (COUNSELOR, GATE, NURSE):
			with self.subTest(job), self.assertRaises(frappe.PermissionError):
				self.call(self.users[job], run, "Camp Decisions")
