# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The sample camp in the middle of its week, with somebody for each job, for the tests that go over the whole staff app."""

from collections.abc import Callable
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.arrive import check_in
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import get_version
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.setup import sample_data
from campit.setup.sample_camp_days import DAYS, NIGHTS
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_person, make_user
from campit.tests.test_navigation import keep_payment_mode
from campit.tests.test_who_prints import SAFEGUARDING
from campit.urgent import make_urgent

FINANCE, FAMILY = "finance", "a parent"


class CampDayTestCase(IntegrationTestCase):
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
		# Each test begins with the same sample camp.
		frappe.db.savepoint("campit_camp_day")
		self.addCleanup(frappe.db.rollback, save_point="campit_camp_day")
		keep_payment_mode(self)
		take_payments("Pay at Camp")
		for switch in ("enable_health_center", "enable_decisions"):
			self.set_switch(switch, 1)
		self.enterContext(patch("campit.cmp_camp.delivery.get_sending_problem", return_value=None))
		for name in ("form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		self.nights, self.days = (
			frappe.db.get_value("Cmp Session", {"title": title}) for title in (NIGHTS, DAYS)
		)

	def set_switch(self, switch: str, value: int) -> None:
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", switch, value)
		frappe.clear_document_cache("Cmp Settings")

	def has_answer(self, path: str, user: str, values: dict, change: Callable | None = None) -> bool:
		"""Whether *user*, after a *change* to them, gets an answer from the method. Nothing that the call did stays."""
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
			frappe.local.response = frappe._dict(docs=[])
		return True

	def find(self, name: str, doctype: str = "Cmp Registration", **filters) -> str:
		"""The registration of *name* for a running camp week, or a record about it."""
		week = {"event": ("in", (self.nights, self.days))}
		place = {"attendee_name": name, **week}
		if doctype == "Cmp Registration":
			return frappe.db.get_value(doctype, place)
		return frappe.db.get_value(doctype, {"registration": self.find(name), **filters})

	def person(self, name: str) -> str:
		return frappe.db.get_value("Cmp Registration", self.find(name), "attendee")

	def get_calls(self) -> dict[str, dict]:
		"""{method: what a screen sends}, about people for whom the answer is yes, in an order that a day can have."""
		key = frappe.generate_hash(length=32)
		late = self.find("Micah Carter")
		waiting = self.find("Josiah Carter")
		frappe.db.set_value("Cmp Registration", waiting, "status", "Pending")
		with self.set_user(self.jobs[GATE]):
			[arrival] = check_in([self.find("Ruby Foster")], frappe.generate_hash(length=32))["arrived"]
		return {
			"campit.arrive.check_in": {"registrations": [late], "client_key": key},
			"campit.arrive.confirm_place": {"registration": waiting},
			"campit.arrive.find_arrivals": {"search": "Carter"},
			"campit.arrive.get_not_here_yet": {"session": self.nights},
			"campit.arrive.record_payment": self.get_payment(late),
			"campit.arrive.undo": {"check_in": arrival["check_in"], "reason": "That was another child"},
			"campit.depart.end_stays": {
				"check_ins": [self.find("Ezra Harper", "Cmp Check In")],
				"reason": "The family took him home",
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
			"campit.depart.get_collector_photo": {"check_in": stay, "key": adult},
			"campit.staff_app.get_camper_photo": {"person": self.person(name)},
			"campit.depart.release": {"check_ins": [stay], "adult": {"key": adult}},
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
		loose = make_medication(row.person, medication_name="Unlabeled Drops")
		first = {"first_dose_on": f"{add_days(nowdate(), 1)} 08:00:00"}
		copy = {"medication": self.find("Mira Patel", medicine)}
		dose = frappe.get_doc("Cmp Medication Dose", {"status": "Missed"})
		given = frappe.get_doc("Cmp Medication Dose", {"medication": copy["medication"]})
		# Its dose is due again.
		frappe.db.delete("Cmp Medication Dose", given.name)
		words = {
			"medication_name": "Rehydration Salts",
			"dose": "1 sachet",
			"is_prn": 1,
			"prn_instructions": "In the heat",
		}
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
				"correction_reason": "The nurse gave it later",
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
			"campit.cmp_health.medicines.refuse_medicine": {
				**noah,
				"medication": loose.name,
				"modified": get_version(loose.modified),
				"reason": "Without a label",
			},
			"campit.cmp_health.medicines.stop": {**copy, "reason": "The doctor said so"},
			"campit.cmp_health.medicines.give_back": copy,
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
