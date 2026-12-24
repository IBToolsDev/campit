# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whom the nurse still has to review, and what a report about health leaves behind."""

from io import BytesIO

import frappe
from frappe.desk.query_report import export_query, run
from frappe.utils import add_days, getdate, nowdate
from openpyxl import load_workbook

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.reports import (
	NOT_REVIEWED_REPORT,
	download_report,
	get_not_reviewed_card,
	get_to_accept_card,
)
from campit.cmp_health.review import review
from campit.tests.people import make_person, make_user


class ReportTestCase(RegistrationTestCase):
	"""Anna comes to two camp weeks and Ben to the later one. The nurse has read neither health form."""

	def setUp(self):
		super().setUp()
		self.nurse = make_user("Camp Nurse")
		self.later = make_open_session(title="Teen Week", start_date=add_days(nowdate(), 40), end_date=None)
		self.next = make_open_session(title="Junior Week", start_date=add_days(nowdate(), 10), end_date=None)
		self.anna, self.ben = (make_person(name, 10) for name in ("Anna", "Ben"))
		for session, person in ((self.later, self.ben), (self.later, self.anna), (self.next, self.anna)):
			make_registration(session, person)
		self.annas = make_profile(self.anna.name, food_allergies="Peanuts")
		self.bens = make_profile(self.ben.name, confirmed_by_family_on=nowdate())

	def run_report(self, user: str | None = None, **filters) -> list[tuple[str, str]]:
		with self.set_user(user or self.nurse):
			rows = run(NOT_REVIEWED_REPORT, filters=filters)["result"]
		ours = {self.annas.name, self.bens.name}
		return [(row["profile"], row["session"]) for row in rows if row["profile"] in ours]

	def download(self, user: str | None = None, report: str = NOT_REVIEWED_REPORT, **filters) -> list[tuple]:
		with self.set_user(user or self.nurse):
			download_report(report, frappe.as_json(filters))
		self.addCleanup(frappe.local.response.clear)
		return list(load_workbook(BytesIO(frappe.local.response.filecontent)).active.values)


class TestNotReviewed(ReportTestCase):
	def test_everyone_stands_there_once_with_the_next_camp_week(self):
		self.assertEqual(
			self.run_report(), [(self.annas.name, self.next.name), (self.bens.name, self.later.name)]
		)
		# In one camp week a finished form comes first.
		self.assertEqual(
			self.run_report(session=self.later.name),
			[(self.bens.name, self.later.name), (self.annas.name, self.later.name)],
		)

	def test_a_review_takes_it_off_the_list_and_a_question_does_not(self):
		before = self.get_card()
		with self.set_user(self.nurse):
			review(self.annas.name, "Reviewed", None, None, self.annas.version)
			review(self.bens.name, "Needs Follow-Up", None, None, self.bens.version, "Which medicine?")
		self.assertEqual(self.run_report(), [(self.bens.name, self.later.name)])
		self.assertEqual(self.get_card(), before - 1)

	def get_card(self) -> int:
		with self.set_user(self.nurse):
			return get_not_reviewed_card()["value"]

	def test_only_who_has_a_place_at_a_camp_week_to_come_is_listed(self):
		frappe.db.set_value("Cmp Registration", {"attendee": self.ben.name}, "status", "Waitlisted")
		over = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)}
		for session in (self.next, self.later):
			frappe.db.set_value("Cmp Session", session.name, over)
		self.assertEqual(self.run_report(), [])

	def test_nobody_else_opens_the_report_or_the_card(self):
		for profile in ("Camp Office", "Camp Treasurer", "Camp Counselor", "Camp Family"):
			user = make_user(profile)
			with self.subTest(profile):
				self.assertRaises(frappe.PermissionError, self.run_report, user)
				self.assertRaises(frappe.PermissionError, self.download, user)
				with self.set_user(user):
					self.assertRaises(frappe.PermissionError, get_not_reviewed_card)
					self.assertRaises(frappe.PermissionError, get_to_accept_card)


class TestMedicinesToAccept(ReportTestCase):
	def is_waiting(self, medicine: str) -> bool:
		with self.set_user(self.nurse):
			card = get_to_accept_card()
		_operator, medicines = card["route_options"]["name"]
		self.assertEqual(card["value"], len(medicines))
		return medicine in medicines

	def test_a_medicine_waits_until_each_camp_week_to_come_has_its_answer(self):
		row = make_medication(self.anna.name).name
		self.assertTrue(self.is_waiting(row))
		for session, waits in ((self.next, True), (self.later, False)):
			registration = {"attendee": self.anna.name, "event": session.name}
			copy = make_medication(
				self.anna.name,
				family_medication=row,
				registration=frappe.db.get_value("Cmp Registration", registration),
				status="Refused",
			)
			with self.subTest(session=session.title):
				self.assertEqual(self.is_waiting(row), waits)
				self.assertFalse(self.is_waiting(copy.name))

	def test_a_medicine_of_someone_without_a_place_does_not_wait(self):
		row = make_medication(self.ben.name).name
		frappe.db.set_value("Cmp Registration", {"attendee": self.ben.name}, "status", "Cancelled")
		self.assertFalse(self.is_waiting(row))


class TestDownload(ReportTestCase):
	def test_it_is_written_down_and_keeps_no_file(self):
		frappe.db.delete("Access Log")
		files = frappe.db.count("File")
		header, *rows = self.download(session=self.later.name)

		self.assertEqual(header[:2], ("Health Form", "Camp Week"))
		self.assertEqual(rows[0][:2], (self.ben.full_name, "Teen Week"))
		self.assertEqual(getdate(rows[0][4]), getdate())
		self.assertEqual(frappe.local.response.filename, f"{NOT_REVIEWED_REPORT}.xlsx")
		[log] = frappe.get_all(
			"Access Log", fields=["user", "report_name", "filters", "export_from", "file_type"]
		)
		self.assertEqual(
			(log.user, log.report_name, log.export_from, log.file_type),
			(self.nurse, NOT_REVIEWED_REPORT, "Cmp Health Profile", "XLSX"),
		)
		self.assertEqual(frappe.parse_json(log.filters), {"session": self.later.name})
		self.assertEqual(frappe.db.count("File"), files)
		self.assertFalse(frappe.db.exists("Prepared Report", {"report_name": NOT_REVIEWED_REPORT}))

	def test_the_export_of_frappe_is_refused(self):
		with self.set_user(self.nurse):
			frappe.local.form_dict = frappe._dict(report_name=NOT_REVIEWED_REPORT, filters="{}")
			self.assertRaises(frappe.PermissionError, export_query)

	def test_only_a_report_about_health_is_sent(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "not about health", self.download, report="Camp Session Roster"
		)
