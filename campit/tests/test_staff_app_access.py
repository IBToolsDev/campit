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
from unittest.mock import patch

import frappe
from frappe.desk.form.load import getdoc
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.arrive import check_in
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import get_version
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, JOBS, NURSE
from campit.navigation import get_desktop_page
from campit.setup import sample_data
from campit.setup.sample_camp_days import DAYS, NIGHTS
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_person, make_user
from campit.tests.shipped import get_app_source, get_call_name
from campit.tests.test_navigation import keep_payment_mode
from campit.tests.test_who_prints import HEALTH_PRINTS, SAFEGUARDING, WEEK_PRINTS
from campit.today import HEALTH_CARDS
from campit.urgent import make_urgent

PAGES = Path(frappe.get_app_path("campit")).parent / "frontend" / "src" / "pages" / "staff"
GUARDS = {"check_duty", "get_duty", "refuse_duty"}
FINANCE, FAMILY = "finance", "a parent"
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


class TestStaffAppAccess(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)
		sample_data.delete_all_data()
		sample_data.create_sample_data()
		logins = sample_data.get_login_users()
		cls.jobs = {
			COUNSELOR: logins["counselor"],
			GATE: logins["gate"],
			NURSE: logins["nurse"],
			# The sample director is the nurse too.
			DIRECTOR: cls.make_worker("Paul", "Camp Office"),
		}
		cls.others = {
			"a guest": "Guest",
			FAMILY: logins["parent"],
			"a parent who must not collect a child": cls.make_kept_parent(),
			FINANCE: cls.make_worker("Hanna", "Camp Treasurer"),
			SAFEGUARDING: cls.make_worker("Lena", "Camp Family", "Camp Safeguarding"),
		}

	@classmethod
	def make_worker(cls, first_name: str, profile: str, *roles: str) -> str:
		"""A user whose staff checks are all current."""
		user = make_user(profile)
		frappe.get_doc("User", user).add_roles(*roles)
		person = make_person(first_name, 40, user=user).name
		sample_data.add_staff_checks([])
		for check_type in ("Background Check", "Child Protection Training"):
			make_check(person, check_type, days=-30)
		return user

	@classmethod
	def make_kept_parent(cls) -> str:
		"""The father of Noah Nguyen, whom he must not collect."""
		user = make_user("Camp Family")
		father = make_person("Leo", 42, last_name="Nguyen", user=user).name
		child = {"child_name": "Noah Nguyen"}
		frappe.db.set_value("Cmp Pickup Restriction", child, "restricted_person", father)
		return user

	def setUp(self):
		keep_payment_mode(self)
		take_payments("Pay at Camp")
		self.enterContext(patch("campit.cmp_camp.delivery.get_sending_problem", return_value=None))
		for name in ("form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		self.nights, self.days = (
			frappe.db.get_value("Cmp Session", {"title": title}) for title in (NIGHTS, DAYS)
		)

	def find(self, name: str, doctype: str = "Cmp Registration", **filters) -> str:
		"""The registration of *name* for a running camp week, or a record about it."""
		week = {"event": ("in", (self.nights, self.days))}
		place = {"attendee_name": name, **week}
		if doctype == "Cmp Registration":
			return frappe.db.get_value(doctype, place)
		return frappe.db.get_value(doctype, {"registration": self.find(name), **filters})

	def person(self, name: str) -> str:
		return frappe.db.get_value("Cmp Registration", self.find(name), "attendee")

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

	def get_calls(self) -> dict[str, dict]:
		"""{method: what a screen sends}, about people for whom the answer is yes."""
		key = frappe.generate_hash(length=32)
		late = self.find("Micah Carter")
		self.waiting = self.find("Josiah Carter")
		frappe.db.set_value("Cmp Registration", self.waiting, "status", "Pending")
		with self.set_user(self.jobs[GATE]):
			[arrival] = check_in([self.find("Ruby Foster")], frappe.generate_hash(length=32))["arrived"]
		return {
			"campit.arrive.check_in": {"registrations": [late], "client_key": key},
			"campit.arrive.confirm_place": {"registration": self.waiting},
			"campit.arrive.find_arrivals": {"search": "Carter"},
			"campit.arrive.get_not_here_yet": {"session": self.nights},
			"campit.arrive.record_payment": self.get_payment(late),
			"campit.arrive.undo": {"check_in": arrival["check_in"], "reason": "Another child"},
			"campit.depart.end_stays": {
				"check_ins": [self.find("Ezra Harper", "Cmp Check In")],
				"reason": "Home",
			},
			"campit.depart.find_departures": {"search": "Kim"},
			**self.get_departure("Timothy Kim"),
			**self.get_cabin_calls(self.find("Samuel Walker"), key),
			**self.get_health_calls(key),
			**self.get_message_calls(key),
		}

	def get_payment(self, registration: str) -> dict:
		household = frappe.db.get_value("Cmp Registration", registration, "household")
		frappe.db.set_value("Cmp Registration", registration, {"price": 40, "amount_due": 40})
		return {"household": household, "amount": 40, "payment_method": "Cash", "seen_balance": 40}

	def get_departure(self, name: str) -> dict[str, dict]:
		stay = self.find(name, "Cmp Check In")
		adult = frappe.db.get_value("Cmp Person", {"full_name": "David Kim"})
		return {
			"campit.depart.release": {"check_ins": [stay], "adult": {"key": adult}},
			"campit.depart.get_collector_photo": {"check_in": stay, "key": adult},
			"campit.staff_app.get_camper_photo": {"person": self.person(name)},
		}

	def get_cabin_calls(self, camper: str, key: str) -> dict[str, dict]:
		incident = {"incident_type": "Safety", "severity": "Minor", "narrative": "A loose board."}
		return {
			"campit.cabin_life.get_cabin": {},
			"campit.cabin_life.get_swim_list": {"session": self.nights},
			"campit.cabin_life.report_missing": {"registrations": [camper], "send_key": key},
			"campit.cabin_life.save_swim_level": {"registration": camper, "swim_level": "Beginner"},
			"campit.cmp_camp.cabins.get_schedule": {"session": self.nights, "day": nowdate()},
			"campit.decisions.get_decisions": {},
			"campit.decisions.record_decision": {
				"registration": camper,
				"decision_type": "Rededication",
				"notes": None,
				"send_key": key,
			},
			"campit.incidents.report_incident": {"values": incident, "people": [], "send_key": key},
		}

	def get_health_calls(self, key: str) -> dict[str, dict]:
		medicine = "Cmp Medication"
		noah = {"registration": self.find("Noah Nguyen")}
		row = frappe.get_doc(
			medicine, {"person": self.person("Noah Nguyen"), "registration": ("is", "not set")}
		)
		sent = {**noah, "medication": row.name, "modified": get_version(row.modified)}
		first = {"first_dose_on": f"{add_days(nowdate(), 1)} 08:00:00"}
		copy = {"medication": self.find("Mira Patel", medicine)}
		dose = frappe.get_doc("Cmp Medication Dose", {"status": "Missed"})
		given = frappe.get_doc("Cmp Medication Dose", {"medication": copy["medication"]})
		# Its dose is due again.
		frappe.db.delete("Cmp Medication Dose", given.name)
		words = {"medication_name": "Salt", "dose": "1", "is_prn": 1, "prn_instructions": "Heat"}
		order = frappe.db.get_value("Cmp Standing Order", {"medication_name": "Antacid"})
		return {
			"campit.cmp_health.after_camp.get_still_open": {},
			"campit.cmp_health.arrivals.get_arrivals": {},
			"campit.cmp_health.as_needed.get_as_needed": {},
			"campit.cmp_health.as_needed.get_camper": {"person": row.person},
			"campit.cmp_health.as_needed.record_as_needed": {
				"person": row.person,
				"reason": "Upset stomach",
				"dose_key": key,
				"standing_order": order,
			},
			"campit.cmp_health.med_pass.correct_dose": {
				"dose": dose.name,
				"status": "Refused",
				"given_on": None,
				"correction_reason": "He was here",
			},
			"campit.cmp_health.med_pass.get_pass": {},
			"campit.cmp_health.med_pass.record_dose": {
				**copy,
				"day": str(given.dose_date),
				"pass_time": given.pass_time,
				"given_on": str(given.given_on),
			},
			"campit.cmp_health.medicines.accept": {**sent, **first, "count_received": 5, "count_per_dose": 1},
			"campit.cmp_health.medicines.add_medicine": {**noah, "values": words, "send_key": key},
			"campit.cmp_health.medicines.count_again": {**copy, "count_left": 5, "reason": "Counted twice"},
			"campit.cmp_health.medicines.give_back": copy,
			"campit.cmp_health.medicines.refuse_medicine": {**sent, "reason": "No label"},
			"campit.cmp_health.medicines.stop": {**copy, "reason": "The doctor said so"},
			"campit.cmp_health.medicines.take_over": noah,
			"campit.cmp_health.visits.get_person": {"person": row.person},
			"campit.cmp_health.visits.get_visits": {},
			"campit.cmp_health.visits.save_visit": {
				"visit": None,
				"person": row.person,
				"values": {"complaint": "A cough"},
				"send_key": key,
				"modified": None,
			},
		}

	def get_message_calls(self, key: str) -> dict[str, dict]:
		urgent = make_urgent("Email", subject="Storm", message="<p>All are safe.</p>")
		urgent.save_by_code(send_key=frappe.generate_hash(length=32), status="Sent")
		words = {"subject": "Hello", "message": "At nine.", "send_key": key}
		return {
			"campit.today.get_today": {},
			"campit.urgent.get_reach": {},
			"campit.urgent.get_sent": {},
			"campit.urgent.get_result": {"message": urgent.name},
			"campit.urgent.get_staff_reach": {"session": self.nights},
			"campit.urgent.send_urgent": words,
			"campit.urgent.send_again": {"message": urgent.name},
			"campit.urgent.message_staff": {"session": self.nights, "channel": "Email", **words},
		}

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
