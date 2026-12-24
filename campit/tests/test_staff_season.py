# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A counselor from the application to the first camp week, each one with their own login: everyone reads the same about
who is ready, and nobody who is not cleared looks ready anywhere.
"""

import frappe
from frappe.desk.query_report import run
from frappe.utils import add_days, cstr, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.staff import add_staff, get_staff_registrations, get_staff_warnings
from campit.cmp_staff.clearance import get_cleared, is_cleared
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import (
	CHECK_TYPE,
	make_type,
)
from campit.cmp_staff.reports import get_not_cleared_card
from campit.form_page import submit_form
from campit.forms_page import get_forms
from campit.health_form import confirm_health_form, save_health_form
from campit.home import get_home
from campit.references import answer_reference
from campit.staff_applications import get_staff_page
from campit.tests.test_health_form import HEALTHY
from campit.tests.test_staff_applications import ApplicationTestCase

WEEKS = ("Junior Week", "Teen Week")


class TestStaffSeason(ApplicationTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_value(CHECK_TYPE, {"is_active": 1}, "is_active", 0)
		self.background = make_type(adults_only=1).name
		self.first_aid = make_type(
			kind="Certification", required_for="Some Positions", positions="Lifeguard"
		).name
		self.abroad = make_type(required_for="Not Required").name
		self.agreement = make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		self.weeks = [
			make_open_session(
				title=title,
				start_date=add_days(nowdate(), days),
				end_date=add_days(nowdate(), days + 5),
				selections=[{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}],
			)
			for title, days in zip(WEEKS, (30, 37), strict=True)
		]

	def test_a_counselor_from_the_application_to_camp(self):
		application = self.get_hired()
		self.assertEqual(self.read_screen(), ("You are on the staff", [], {}))

		places = self.place()
		to_do = {"Staff Agreement": "Missing", "Health form": "Missing", self.background: "Missing"}
		self.assertEqual(self.read_screen(), ("You are on the staff", list(WEEKS), to_do))
		self.check_all(cleared=False, missing={"Staff Agreement", "Health form"})

		# The camp orders the check, and the result comes.
		check = self.call(self.office, make_check, self.person, self.background, "Requested")
		self.assertEqual(self.read_screen()[2][self.background], "Waiting")
		self.check_all(cleared=False, missing={"Staff Agreement", "Health form"})
		check.reload().update({"status": "Cleared", "completed_on": nowdate()})
		self.call(self.office, check.save)
		self.check_all(cleared=True, missing={"Staff Agreement", "Health form"})

		self.sign(places)
		self.fill_in_health_form()
		self.assertEqual(self.read_screen(), ("You are on the staff", list(WEEKS), {}))
		self.check_all(cleared=True, missing=set())

		# Later the camp hears something. No position needs this check, and it still ends all of it at once.
		self.call(self.office, make_check, self.person, self.abroad, "Not Cleared")
		self.assertEqual(self.read_screen()[2], {self.abroad: "Call the Camp"})
		self.check_all(cleared=False, missing=set())
		self.assertEqual(application.reload().stage, "Hired")

	def get_hired(self):
		"""Micah applies, his referees answer, and the office moves the card."""
		application = self.apply(weeks="All summer")
		self.assertEqual(self.read_screen(), ("We have your application", [], {}))
		answers = {"how_long": "Ten years", "any_reason": "No", "details": "He is patient."}
		for number, address in enumerate(self.addresses, 1):
			[key] = self.get_keys(address)
			self.call("Guest", answer_reference, key, answers)
			referees = self.call(self.micah, get_staff_page)["application"]["referees"]
			self.assertEqual(sum(referee["is_answered"] for referee in referees), number)
			self.assertNotIn("patient", cstr(referees))
		for stage in ("Interview", "Offered", "Hired"):
			self.move(application, stage)
		self.assertIn("Camp Staff", frappe.get_roles(self.micah))
		return application

	def place(self) -> list[str]:
		"""The office places Micah in both camp weeks, after it read what he lacks."""
		names = [week.name for week in self.weeks]
		said = self.call(self.office, get_staff_warnings, self.person, names, "Counselor")
		self.assertEqual((said["refusals"], said["questions"]), ([], {}))
		self.assertEqual(said["notes"], [f"Micah, {self.background}: Missing."])
		key = frappe.generate_hash(length=32)
		return self.call(self.office, add_staff, self.person, names, "Counselor", key, [])

	def sign(self, places: list[str]) -> None:
		form = self.agreement
		self.call(
			self.micah,
			submit_form,
			form=form.name,
			registrations=places[:1],
			answers={},
			send_key=frappe.generate_hash(length=20),
			version=form.version,
			signer_name="Micah Testfamily",
			agreed=True,
		)

	def fill_in_health_form(self) -> None:
		modified = self.call(self.micah, save_health_form, self.person, HEALTHY)
		key = frappe.generate_hash(length=20)
		self.call(self.micah, confirm_health_form, self.person, key, [], modified)

	def read_screen(self) -> tuple[str, list[str], dict[str, str]]:
		"""(what the application says, the camp weeks, {item: state} of what is to do) on the Staff screen of Micah, who
		reads the same under Forms.
		"""
		page = self.call(self.micah, get_staff_page)
		items = {item["label"]: item["state"] for item in page["items"]}
		self.assertEqual(page["is_ready"], not items)
		people = self.call(self.micah, get_forms)["people"]
		listed = {item["label"]: item["state"] for person in people for item in person["items"]}
		self.assertEqual({label: state for label, state in listed.items() if state != "Done"}, items)
		self.assertEqual([person["ready"] for person in people], [not items] if people else [])
		self.assertEqual(len(self.call(self.micah, get_home)["cards"]), len(page["weeks"]))
		return page["application"]["text"], [week["session_title"] for week in page["weeks"]], items

	def check_all(self, cleared: bool, missing: set[str]) -> None:
		"""The report, the card, the summary and `is_cleared` say the same of both camp weeks."""
		places = get_staff_registrations({"attendee": self.person})
		last_days = {week.name: week.end_date for week in self.weeks}
		for place in places:
			self.assertEqual(is_cleared(self.person, "Counselor", last_days[place.event]), cleared)
		self.assertEqual(get_cleared(places), {place.name: cleared for place in places})

		with self.set_user(self.office):
			rows = [
				row
				for row in run("Camp Staff Clearance", filters={})["result"]
				if row["attendee"] == self.person
			]
			not_cleared = run("Camp Staff Clearance", filters={"only_not_cleared": 1})["result"]
			card = get_not_cleared_card()["value"]
		self.assertEqual({row["registration"] for row in rows}, {place.name for place in places})
		for row in rows:
			self.assertEqual(row["is_cleared"], "Yes" if cleared else "No")
			self.assertEqual({name for name in row["missing"].split(", ") if name}, missing)
		self.assertEqual(card, len({row["attendee"] for row in not_cleared}))
		self.assertEqual(self.person in {row["attendee"] for row in not_cleared}, not cleared)

		is_done = cleared and not missing
		for place in places:
			status = frappe.db.get_value("Cmp Registration", place.name, ["forms_status", "missing_items"])
			self.assertEqual(status[0], "Complete" if is_done else "Missing")
			self.assertEqual("Staff checks" in cstr(status[1]).splitlines(), not cleared)
