# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets an answer from each method of the staff app, from each record, report, card and print of the camp days, on
the sample camp: a guest, parents, each job, and each job after a staff check has ended or was not cleared.

A new method that asks `duty.check_duty`, or that a page of the staff app calls, needs a line in METHODS.
"""

import ast
import re
from collections.abc import Callable
from pathlib import Path

import frappe
from frappe.desk.form.load import getdoc
from frappe.desk.query_report import run
from frappe.utils import add_days, nowdate

from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, JOBS, NURSE
from campit.navigation import get_desktop_page
from campit.tests.camp_day import FINANCE, CampDayTestCase
from campit.tests.shipped import get_app_source, get_call_name
from campit.tests.test_who_prints import HEALTH_PRINTS, SAFEGUARDING, WEEK_PRINTS
from campit.today import HEALTH_CARDS

PAGES = Path(frappe.get_app_path("campit")).parent / "frontend" / "src" / "pages" / "staff"
GUARDS = {"check_duty", "get_duty", "refuse_duty"}
# A Camp Manager does everything at the gate too.
AT_THE_GATE = {GATE, DIRECTOR}
# Who gets an answer from each method. Everyone else gets a refusal.
METHODS = {
	"campit.arrive.check_in": AT_THE_GATE,
	"campit.arrive.confirm_place": {DIRECTOR},
	"campit.arrive.find_arrivals": AT_THE_GATE,
	"campit.arrive.get_not_here_yet": AT_THE_GATE,
	"campit.arrive.record_payment": {DIRECTOR},
	"campit.arrive.undo": AT_THE_GATE,
	"campit.cabin_life.get_cabin": {COUNSELOR},
	"campit.cabin_life.get_swim_list": {COUNSELOR},
	"campit.cabin_life.report_missing": {COUNSELOR},
	"campit.cabin_life.save_swim_level": {COUNSELOR},
	"campit.cmp_camp.cabins.get_schedule": {COUNSELOR},
	"campit.cmp_health.after_camp.get_still_open": {NURSE},
	"campit.cmp_health.arrivals.get_arrivals": {NURSE},
	"campit.cmp_health.as_needed.get_as_needed": {NURSE},
	"campit.cmp_health.as_needed.get_camper": {NURSE},
	"campit.cmp_health.as_needed.record_as_needed": {NURSE},
	"campit.cmp_health.med_pass.correct_dose": {NURSE},
	"campit.cmp_health.med_pass.get_pass": {NURSE},
	"campit.cmp_health.med_pass.record_dose": {NURSE},
	"campit.cmp_health.medicines.accept": {NURSE},
	"campit.cmp_health.medicines.add_medicine": {NURSE},
	"campit.cmp_health.medicines.count_again": {NURSE},
	"campit.cmp_health.medicines.give_back": {NURSE},
	"campit.cmp_health.medicines.refuse_medicine": {NURSE},
	"campit.cmp_health.medicines.stop": {NURSE},
	"campit.cmp_health.medicines.take_over": {NURSE},
	"campit.cmp_health.visits.get_person": {NURSE},
	"campit.cmp_health.visits.get_visits": {NURSE},
	"campit.cmp_health.visits.save_visit": {NURSE},
	"campit.decisions.get_decisions": {COUNSELOR},
	"campit.decisions.record_decision": {COUNSELOR},
	"campit.depart.end_stays": {DIRECTOR},
	"campit.depart.find_departures": AT_THE_GATE,
	"campit.depart.get_collector_photo": AT_THE_GATE,
	"campit.depart.release": AT_THE_GATE,
	"campit.incidents.report_incident": set(JOBS),
	"campit.staff_app.get_camper_photo": set(JOBS),
	"campit.today.get_today": {DIRECTOR},
	"campit.urgent.get_reach": {DIRECTOR},
	"campit.urgent.get_result": {DIRECTOR},
	"campit.urgent.get_sent": {DIRECTOR},
	"campit.urgent.get_staff_reach": {DIRECTOR},
	"campit.urgent.message_staff": {DIRECTOR},
	"campit.urgent.send_again": {DIRECTOR},
	"campit.urgent.send_urgent": {DIRECTOR},
}
# It says which jobs somebody has, and that is none for a parent.
FOR_EVERYONE = {"campit.staff_app.get_staff_app"}
# Who opens a record of the camp days on the office pages.
RECORDS = {
	"Cmp Check In": {DIRECTOR, SAFEGUARDING},
	"Cmp Cabin": {DIRECTOR, NURSE},
	"Cmp Medication": {NURSE},
	"Cmp Medication Dose": {NURSE},
	"Cmp Health Visit": {NURSE},
	"Cmp Standing Order": {NURSE},
	"Cmp Incident": {DIRECTOR, NURSE, SAFEGUARDING},
	"Cmp Decision": {DIRECTOR},
}
REPORTS = {
	"Camp Attendance": {DIRECTOR},
	"Camp Decisions": {DIRECTOR},
	"Camp Swim Levels": {DIRECTOR},
	"Camp Allergies by Cabin": {NURSE},
	"Camp Health Log": {NURSE},
	"Camp Medications by Pass Time": {NURSE},
	"Camp Missed Doses": {NURSE},
	"Camp Staff Clearance": {DIRECTOR},
}
# The number cards of the camp days on the page Camp, for whoever reads their records.
STAY_CARDS = (
	"Camp Campers at Camp",
	"Camp Staff at Camp",
	"Camp Still to Come Today",
	"Camp Came Today",
	"Camp Still to Leave Today",
	"Camp Left Today",
)


def get_guarded() -> set[str]:
	"""The whitelisted methods that ask `check_duty`, themselves or through a function that they call."""
	source = get_app_source()
	return {
		path
		for module, path, function in source.get_whitelisted()
		if source.reaches(
			module, function, lambda node: isinstance(node, ast.Call) and get_call_name(node) in GUARDS
		)
	}


def get_called(text: str) -> set[str]:
	"""The whitelisted methods that a page with *text* names."""
	whitelisted = {path for _module, path, _function in get_app_source().get_whitelisted()}
	return set(re.findall(r"campit(?:\.\w+)+", text)) & whitelisted


class TestStaffAppAccess(CampDayTestCase):
	def test_each_method_of_the_staff_app_has_a_line(self):
		self.assertEqual(get_guarded(), METHODS.keys() | FOR_EVERYONE, "Write down who may call it")
		called = set().union(*(get_called(page.read_text()) for page in PAGES.rglob("*.[vt][us]*")))
		self.assertTrue(called)
		self.assertLessEqual(called, METHODS.keys() | FOR_EVERYONE, "Write down who may call it")

	def test_a_method_that_only_a_page_names_is_found(self):
		self.assertEqual(
			get_called("post('campit.home.get_home'); get_nothing('campit.home.get_card')"),
			{"campit.home.get_home"},
		)

	def test_each_method(self):
		calls = self.get_calls()
		self.assertEqual(calls.keys(), METHODS.keys())
		people = {who: (user, None) for who, user in {**self.jobs, **self.others}.items()}
		for job, user in self.jobs.items():
			people[f"{job}, ended"] = (user, self.end_checks)
			people[f"{job}, not cleared"] = (user, self.refuse_check)
		for path, jobs in METHODS.items():
			# Without a check, a child still gets their medicine, and somebody keeps the camp safe.
			expected = jobs | {f"{job}, ended" for job in jobs & {NURSE, DIRECTOR}}
			answered = {
				who for who, (user, change) in people.items() if self.asks(path, user, calls[path], change)
			}
			with self.subTest(path):
				self.assertEqual(answered, expected)

	def asks(self, path: str, user: str, values: dict, change: Callable | None) -> bool:
		"""Whether *user* gets an answer. Nothing that the call did stays."""
		frappe.db.savepoint("campit_access")
		if change:
			change(user)
		frappe.local.response, frappe.local.form_dict = frappe._dict(docs=[]), frappe._dict()
		try:
			with self.set_user(user):
				frappe.get_attr(path)(**values)
		except frappe.PermissionError:
			return False
		except frappe.DoesNotExistError:
			# Nobody of the sample camp has a photo, and only who may see it reads that.
			self.assertTrue(path.endswith("_photo"), path)
		finally:
			frappe.clear_messages()
			frappe.db.rollback(save_point="campit_access")
			# The savepoint does not empty what Frappe keeps of the settings and of the roles.
			frappe.local.response = frappe._dict(docs=[])
		return True

	def end_checks(self, user: str) -> None:
		person = {"person": frappe.db.get_value("Cmp Person", {"user": user})}
		frappe.db.set_value("Cmp Background Check", person, "expires_on", add_days(nowdate(), -1))

	def refuse_check(self, user: str) -> None:
		person = frappe.db.get_value("Cmp Person", {"user": user})
		make_check(person, "Background Check", status="Not Cleared", days=0)

	def get_readers(self, call: Callable) -> set[str]:
		"""Those of all the users who get something from *call*."""
		readers = set()
		for who, user in {**self.jobs, **self.others}.items():
			frappe.local.response = frappe._dict(docs=[])
			with self.set_user(user):
				try:
					if call():
						readers.add(who)
				except frappe.PermissionError:
					pass
			frappe.clear_messages()
		return readers

	def test_each_record(self):
		for doctype, readers in RECORDS.items():
			name = frappe.get_all(doctype, limit=1, pluck="name")[0]
			with self.subTest(doctype):
				self.assertEqual(self.get_readers(lambda: getdoc(doctype, name) or True), readers)
				self.assertEqual(self.get_readers(lambda: frappe.get_list(doctype)), readers)

	def test_each_report(self):
		for report, readers in REPORTS.items():
			with self.subTest(report):
				self.assertEqual(
					self.get_readers(lambda: run(report, filters={"session": self.nights})["result"]), readers
				)

	def test_each_card(self):
		for card in (*STAY_CARDS, *HEALTH_CARDS):
			readers = {DIRECTOR} if card in HEALTH_CARDS else {DIRECTOR, SAFEGUARDING}
			with self.subTest(card):
				count = frappe.get_attr(frappe.db.get_value("Number Card", card, "method"))
				self.assertEqual(self.get_readers(lambda count=count: "value" in count()), readers)
				self.assertEqual(self.get_readers(lambda card=card: card in self.get_shown_cards()), readers)

	def get_shown_cards(self) -> set[str]:
		found = get_desktop_page(frappe.as_json({"name": "Camp", "title": "Camp", "public": 1}))
		return {row.get("number_card_name") for row in found["number_cards"]["items"]}

	def test_each_print(self):
		"""With a user of each kind on the sample camp. That no print is missing is in test_who_prints.py."""
		prints = dict(WEEK_PRINTS) | {
			name: (method, {NURSE}) for name, (method, _own) in HEALTH_PRINTS.items()
		}
		for name, (method, readers) in prints.items():
			with self.subTest(name):
				self.assertEqual(
					self.get_readers(lambda method=method: method("Cmp Session", self.nights)), readers
				)
