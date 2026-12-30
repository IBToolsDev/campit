# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The screen Report: everyone on duty can send one, and nobody reads it back."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.utils import add_to_date, now_datetime

from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, JOBS, NURSE
from campit.incidents import report_incident
from campit.tests.reads import REFUSED, answer, get_reads
from campit.tests.test_orders import make_key
from campit.tests.test_staff_app import NOT_FOUND, StaffAppTestCase

INCIDENT = "Cmp Incident"
FACT = "Wombatshed"


class TestReport(StaffAppTestCase):
	def setUp(self):
		super().setUp()
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		frappe.db.delete(INCIDENT)
		frappe.db.delete("Notification Log")
		frappe.cache.delete(frappe.cache.make_key("campit_incidents_wait:office"))
		self.tell = self.enterContext(patch("campit.cmp_camp.alarms.tell"))
		# So that everyone but the counselor has one camp week too.
		frappe.db.set_value("Cmp Session", {"name": ("!=", self.week.name)}, "end_date", self.day(-400))

	def report(self, job: str = COUNSELOR, people: list | None = None, key: str | None = None, **values):
		values = {
			"incident_type": "Injury",
			"severity": "Minor",
			"narrative": f"Fell at the {FACT}",
			**values,
		}
		people = people if people is not None else [{"person_name": "A visitor", "role": "Witness"}]
		self.assertIsNone(self.call(self.users[job], report_incident, values, people, key or make_key()))
		return frappe.get_last_doc(INCIDENT) if frappe.db.count(INCIDENT) else None

	def test_every_job_can_report_and_nobody_else(self):
		values = {"incident_type": "Injury", "severity": "Minor", "narrative": FACT}
		self.assert_only(JOBS, report_incident, values, [{"person_name": "Sam"}], make_key())
		for job in JOBS:
			with self.subTest(job):
				incident = self.report(job)
				self.assertEqual((incident.reported_by, incident.event), (self.users[job], self.week.name))
				self.assertEqual(incident.first_narrative, f"Fell at the {FACT}")

	def test_the_people_are_own_campers_or_names(self):
		people = [
			{"registration": self.anna.name, "role": "Involved"},
			{"person_name": "Sam", "role": "Witness"},
		]
		incident = self.report(people=people)
		self.assertEqual(
			[(row.person, row.person_name, row.role) for row in incident.persons],
			[(self.anna.attendee, None, "Involved"), (None, "Sam", "Witness")],
		)
		values = {"incident_type": "Injury", "narrative": FACT, "severity": "Minor"}
		for job, registration in ((COUNSELOR, self.ben), (GATE, self.anna), (DIRECTOR, self.anna)):
			with self.subTest(job):
				strangers = [{"registration": registration.name}]
				self.assert_refused(
					self.users[job], NOT_FOUND, report_incident, values, strangers, make_key()
				)
		self.assertEqual(self.report(people=[]).persons, [], "A window broke")

	def test_the_reporter_reads_nothing_of_it(self):
		incident = self.report(people=[{"registration": self.anna.name}], area=FACT)
		reads = get_reads(INCIDENT, incident.name, "narrative", self.anna.attendee, {"area": FACT})
		comments = {"doctype": "Comment", "fields": ["content"], "filters": {"reference_name": incident.name}}
		for job in (COUNSELOR, GATE):
			with self.set_user(self.users[job]):
				for way, read in reads.items():
					with self.subTest(job=job, way=way):
						self.assertRaises(REFUSED, answer, read)
				self.assertRaises(REFUSED, client.get_list, **comments)
				self.assertFalse(incident.has_permission("read"))

	def test_only_the_fields_of_the_screen_count(self):
		incident = self.report(
			reported_by=self.users[GATE],
			status="Closed",
			name="mine",
			owner="Guest",
			first_narrative="Nothing",
		)
		self.assertEqual((incident.status, incident.reported_by), ("Open", self.users[COUNSELOR]))
		self.assertEqual(
			(incident.first_narrative, incident.owner), (incident.narrative, incident.reported_by)
		)
		self.assertNotEqual(incident.name, "mine")
		self.assertRaises(frappe.ValidationError, self.report, narrative="")
		self.assertRaises(frappe.ValidationError, self.report, incident_type="Party")

	def test_the_time_is_now_or_earlier(self):
		self.assertLess((now_datetime() - self.report().occurred_on).total_seconds(), 60)
		earlier = add_to_date(now_datetime(), hours=-3).replace(microsecond=0)
		self.assertEqual(self.report(occurred_on=str(earlier)).occurred_on, earlier)
		later = str(add_to_date(now_datetime(), hours=1))
		with self.assertRaisesRegex(frappe.ValidationError, "not in the future"):
			self.report(occurred_on=later)

	def test_the_camp_week_is_one_of_now(self):
		second = self.make_running_week("Senior Week")
		self.assertIsNone(self.report(GATE).event, "Nobody knows which")
		self.assertEqual(self.report(GATE, event=second.name).event, second.name)
		past = self.make_running_week("Last Year", -400, -394)
		self.assertIsNone(self.report(GATE, event=past.name).event)
		# The camper says it, for a counselor of both.
		self.assertEqual(self.report(people=[{"registration": self.anna.name}]).event, self.week.name)

	def test_who_is_told(self):
		"""An ordinary one gives the office one notice a day, an urgent one an alarm, and a confidential one neither."""

		def get_notices() -> list[str]:
			filters = {"for_user": self.users[DIRECTOR]}
			return frappe.get_all("Notification Log", filters=filters, pluck="link")

		self.report()
		self.report(NURSE)
		self.assertEqual(get_notices(), ["/desk/cmp-incident?status=Open"])
		self.tell.assert_not_called()

		self.report(severity="Urgent")
		self.assertEqual([call.args[:2] for call in self.tell.call_args_list], [("Camp Manager", "urgent")])

		self.tell.reset_mock()
		self.report(severity="Urgent", is_confidential=1)
		self.assertEqual(
			[call.args[:2] for call in self.tell.call_args_list], [("Camp Safeguarding", "report")]
		)
		self.assertEqual(len(get_notices()), 1)

	def test_a_second_tap_stores_one(self):
		key = make_key()
		self.report(key=key)
		self.report(key=key, narrative="Again")
		self.assertEqual(frappe.db.count(INCIDENT), 1)
