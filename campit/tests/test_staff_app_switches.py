# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The staff app, the reports and the prints on the sample camp with each switch off, and as each camp type of the setup
wizard leaves the switches. test_switches.py has what the office pages hide.
"""

import frappe
from frappe.desk.query_report import run

from campit.arrive import check_in
from campit.cmp_staff.duty import DIRECTOR, JOBS, NURSE
from campit.navigation import SWITCHED_LINKS
from campit.setup import wizard
from campit.staff_app import get_staff_app
from campit.tests.camp_day import CampDayTestCase
from campit.tests.test_staff_app_access import METHODS, REPORTS
from campit.tests.test_who_prints import HEALTH_PRINTS, WEEK_PRINTS
from campit.today import get_today
from campit.web_app import get_boot

# {switch: the methods that refuse everyone while it is off}. A new method of such a tool needs a line.
SWITCHED_METHODS = {
	"enable_health_center": {path for path, jobs in METHODS.items() if jobs == {NURSE}},
	"enable_decisions": {"campit.decisions.get_decisions", "campit.decisions.record_decision"},
	"payment_mode": {"campit.arrive.record_payment"},
	"security_codes": set(),
}
SWITCHED_PRINTS = {"enable_health_center": {"Camp MAR Sheet"}}
ON = {"enable_health_center": 1, "enable_decisions": 1, "payment_mode": "Pay at Camp", "security_codes": 1}


class TestStaffAppSwitches(CampDayTestCase):
	def turn(self, switches: dict) -> None:
		for switch, value in {**ON, **switches}.items():
			self.set_switch(switch, value)

	def get_off(self) -> set[str]:
		settings = frappe.get_cached_doc("Cmp Settings")
		return {switch for switch in SWITCHED_METHODS if settings.get(switch) in (0, "Free")}

	def assert_what_works(self, calls: dict) -> None:
		"""Whatever belongs to no switch that is off has an answer, and nothing else."""
		off = self.get_off()

		def without(names, switched: dict) -> set[str]:
			return set(names) - {name for switch in off for name in switched.get(switch, ())}

		self.assertEqual(
			{path for path, jobs in METHODS.items() if self.works(path, jobs, calls[path])},
			without(METHODS, SWITCHED_METHODS),
		)
		self.assertEqual(
			{report for report, [reader] in REPORTS.items() if self.runs(report, self.jobs[reader])},
			without(REPORTS, SWITCHED_LINKS),
		)
		prints = {name: row[0] for name, row in {**WEEK_PRINTS, **HEALTH_PRINTS}.items()}
		self.assertEqual(
			{name for name, method in prints.items() if self.prints(method)}, without(prints, SWITCHED_PRINTS)
		)
		self.assert_the_app_fits(off)

	def works(self, path: str, jobs: set[str], values: dict) -> bool:
		try:
			return self.has_answer(path, self.jobs[next(job for job in JOBS if job in jobs)], values)
		except frappe.ValidationError:
			return False

	def runs(self, report: str, user: str) -> bool:
		with self.set_user(user):
			try:
				run(report, filters={"session": self.nights})
			except (frappe.PermissionError, frappe.ValidationError):
				return False
		return True

	def prints(self, method) -> bool:
		"""Whether the director or the nurse gets the sheet."""
		for job in (DIRECTOR, NURSE):
			with self.set_user(self.jobs[job]):
				try:
					method("Cmp Session", self.nights)
					return True
				except (frappe.PermissionError, frappe.ValidationError):
					pass
		return False

	def assert_the_app_fits(self, off: set[str]) -> None:
		"""The tabs, the numbers of Today and the code that the gate says to the family."""
		has_nurse = "enable_health_center" not in off
		with self.set_user(self.jobs[NURSE]):
			self.assertEqual(NURSE in get_staff_app()["jobs"], has_nurse)
			self.assertEqual(
				{switch for switch, is_on in get_boot()["campit"]["switches"].items() if not is_on} & set(ON),
				off - {"payment_mode"},
			)
		with self.set_user(self.jobs[DIRECTOR]):
			numbers = {row["key"] for row in get_today()["numbers"]}
		for number, switch in {
			"health_center": "enable_health_center",
			"missed_doses": "enable_health_center",
			"balances": "payment_mode",
		}.items():
			self.assertEqual(number in numbers, switch not in off, number)

		frappe.db.savepoint("campit_code")
		with self.set_user(self.jobs[DIRECTOR]):
			key, reason = frappe.generate_hash(length=32), "Her mother signs it now"
			[arrival] = check_in([self.find("Isabella Ramirez")], key, reason)["arrived"]
		frappe.db.rollback(save_point="campit_code")
		self.assertEqual(bool(arrival["code"]), "security_codes" not in off)

	def test_each_switch_that_is_off(self):
		calls = self.get_calls()
		for switch in (None, *ON):
			with self.subTest(switch):
				self.turn({switch: "Free" if switch == "payment_mode" else 0} if switch else {})
				self.assertEqual(self.get_off(), {switch} if switch else set())
				self.assert_what_works(calls)

	def test_each_camp_type_of_the_wizard(self):
		calls = self.get_calls()
		for camp_type in wizard.get_presets():
			with self.subTest(camp_type):
				wizard.apply_setup({"camp_name": "Pine Lake Camp", "camp_type": camp_type})
				self.assert_what_works(calls)
