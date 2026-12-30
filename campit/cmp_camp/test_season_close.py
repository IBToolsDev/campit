# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Season Close: a row for each thing that is still open, none once it is closed in its own place, and no hint at what
the reader may not open."""

import calendar
import re

import frappe
from frappe.desk.query_report import run
from frappe.model.document import Document
from frappe.utils import add_days, format_date, getdate, nowdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import APPLICATION
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.hiring import RESPONSE
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_health.medicines import give_back
from campit.cmp_staff.duty import DIRECTOR, GATE, NURSE
from campit.cmp_staff.gate import take_gate_away
from campit.depart import release
from campit.payment_mode import PAY_AT_CAMP
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.clock import at
from campit.tests.money import keep_currency, refund, take_payments
from campit.tests.people import make_household, make_person, make_user
from campit.tests.reads import answer
from campit.tests.test_arrive import GateTestCase
from campit.tests.test_navigation import keep_payment_mode, set_payment_mode

REPORT = "Camp Season Close"
NOTHING_LEFT = "Nothing is left for you to close. Thank you for this season."
# From today, on which Junior Week goes on until the fourth day.
WEEK_AFTER = 11


def make_application(person: Document, stage: str = "Interview") -> Document:
	form = {"doctype": "Cmp Question Set", "title": "To Serve", "kind": APPLICATION, "is_active": 1}
	form["questions"] = [{"label": "Why?", "question_type": "Small Text"}]
	application = {
		"doctype": RESPONSE,
		"question_set": frappe.get_doc(form).insert().name,
		"person": person.name,
		"first_name": person.first_name,
		"last_name": person.last_name,
		"email": "omar@example.com",
		"stage": stage,
	}
	application = frappe.get_doc(application)
	application.flags.set_by_code = True
	return application.insert(ignore_permissions=True)


class SeasonCloseTestCase(GateTestCase):
	"""A season with one camp week, Junior Week, for the Camp Manager `users[DIRECTOR]`."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		keep_payment_mode(self)
		for doctype, field in (("Cmp Session", "name"), ("Cmp Registration", "event")):
			frappe.db.delete(doctype, {field: ("!=", self.week.name)})
		for doctype in ("Cmp Incident", "Cmp Health Visit", "Cmp Medication", RESPONSE):
			frappe.db.delete(doctype)
		others = {"name": ("not in", [person.name for person in self.people.values()])}
		frappe.db.set_value("Cmp Person", others, "user", None)
		# No day of the test is the first one of a season.
		month = calendar.month_name[(getdate().month + 5) % 12 + 1]
		self.enterContext(self.change_settings("Cmp Settings", season_start_month=month))
		self.manager = self.users[DIRECTOR]

	def close_gate(self) -> None:
		self.call(self.manager, take_gate_away, self.people[GATE].name)

	def read(self, days: int = WEEK_AFTER, user: str | None = None, **filters) -> dict:
		"""The report as *user* gets it so many *days* from today."""
		with at(f"{self.day_from_now(days)} 09:00"), self.set_user(user or self.manager):
			return run(REPORT, filters=filters)

	def day_from_now(self, days: int) -> str:
		return add_days(self.today, days)

	@property
	def today(self) -> str:
		return add_days(self.week.start_date, 2)

	def get_rows(self, days: int = WEEK_AFTER, user: str | None = None, **filters) -> list[tuple]:
		result = self.read(days, user, **filters)["result"]
		return [(row["what"], row["detail"], row["session"]) for row in result]

	def add_visit(self, person: Document) -> Document:
		visit = {"doctype": "Cmp Health Visit", "person": person.name, "complaint": "Zebrafish"}
		return self.call(self.users[NURSE], frappe.get_doc(visit).insert)


class TestSeasonClose(SeasonCloseTestCase):
	def make_everything_open(self) -> None:
		[stay] = self.arrive(self.bens)["arrived"]
		self.stay = stay["check_in"]
		self.arrive(self.mias)
		copy = {"registration": self.mias.name, "event": self.week.name}
		self.medicines = [
			make_medication(self.mia.name, **copy, status=status, medication_name=name)
			for status, name in (("Accepted", "Zebrafish Oil"), ("Stopped", "Zebrafish Cream"))
		]
		for values in (
			{"status": "Returned"},
			{"status": "Refused"},
			{"self_carry": 1, "status": "Accepted"},
		):
			make_medication(self.mia.name, **{**copy, **values})
		self.visit = self.add_visit(self.mia)
		self.incident = self.call(self.manager, make_incident, self.ben.name, event=self.week.name)

		take_payments(PAY_AT_CAMP)
		self.senior = self.make_running_week(
			"Senior Week", -1, 3, selections=[{"selection": "Camper", "price": 150}]
		)
		self.homes = {}
		for name in ("Dora", "Eli"):
			camper = make_person(name, 15)
			self.homes[name] = make_household(name, {camper.name: "Child"}).name
			registration = self.register(camper, self.senior)
		self.payment = self.pay(self.homes["Eli"], 150)
		registration.reload().cancel("Sick")
		self.application = make_application(make_person("Omar", 30))

	def send_mia_home(self) -> None:
		"""The nurse forgot her medicine."""
		stay = frappe.db.get_value("Cmp Check In", {"registration": self.mias.name}, "name")
		self.call(self.manager, release, [stay], {"key": self.lea.name})

	def pay(self, household: str, amount: float) -> Document:
		payment = frappe.new_doc("Cmp Payment")
		payment.save_by_code(
			household=household, amount=amount, payment_method="Check", status="Paid", received_on=nowdate()
		)
		return payment

	def close_everything(self) -> list:
		"""One call for each row of the report, in the place that it names."""
		nurse, incident = self.users[NURSE], frappe.get_doc("Cmp Incident", self.incident.name)
		visit = frappe.get_doc("Cmp Health Visit", self.visit.name)
		application = frappe.get_doc(RESPONSE, self.application.name)

		def give_medicines_back():
			for medicine in self.medicines:
				give_back(medicine.name)

		return [
			lambda: self.call(self.manager, release, [self.stay], {"key": self.lea.name}),
			lambda: self.call(nurse, give_medicines_back),
			lambda: self.call(nurse, visit.update({"outcome": "Other"}).save),
			lambda: self.call(self.manager, incident.update({"status": "Reviewed"}).save),
			lambda: self.pay(self.homes["Dora"], 150),
			lambda: refund(self.payment.reload(), 150),
			lambda: self.call(self.manager, application.update({"stage": "Not Hired"}).save),
			self.close_gate,
		]

	def test_each_thing_has_a_row_until_somebody_closes_it_in_its_own_place(self):
		self.make_everything_open()
		self.send_mia_home()
		week, today = self.week.name, format_date(nowdate())
		expected = [
			("Still at camp", "Ben Testfamily", week),
			("Medicines", "2 medicines are still with the nurse", week),
			("Health visits", "1 health visit is still open", week),
			("Incident", f"Injury on {today}", week),
			("Money", "1 registration is not paid in full", None),
			("Money", "1 registration gets money back", None),
			("Application", "Omar Testfamily: Interview", None),
			("Gate", "Joel Testfamily can still check campers in and out", None),
		]
		self.assertEqual(self.get_rows(), expected)
		with at(f"{self.day_from_now(WEEK_AFTER)} 09:00"):
			for close in self.close_everything():
				close()
				expected.pop(0)
				rows = self.read()["result"]
				with self.subTest(left=len(expected)):
					self.assertEqual([(row["what"], row["detail"], row["session"]) for row in rows], expected)
			report = self.read()
		self.assertEqual((report["result"], report["message"]), ([], NOTHING_LEFT))

	def test_each_row_says_where_it_is_closed(self):
		self.make_everything_open()
		places = {row["what"]: (row["action"], row["link"]) for row in self.read()["result"][:-4]}
		self.assertEqual(
			places,
			{
				"Still at camp": ("Release Them in the Camp App", "/camp/staff/depart"),
				"Medicines": ("Ask the nurse", None),
				"Health visits": ("Ask the nurse", None),
				"Incident": ("Review the Incident", f"/desk/cmp-incident/{self.incident.name}"),
			},
		)
		unpaid, money_back, application, gate = (row["link"] for row in self.read()["result"][-4:])
		for link, status in ((unpaid, "Unpaid"), (money_back, "Refund%20Due")):
			self.assertTrue(link.startswith(f"/desk/cmp-registration?payment_status={status}&event="))
			self.assertIn(self.senior.name, link)
		self.assertEqual(application, f"/desk/cmp-form-response/{self.application.name}")
		self.assertEqual(gate, f"/desk/cmp-person/{self.people[GATE].name}")

	def test_the_nurse_has_no_name_in_it(self):
		self.make_everything_open()
		self.send_mia_home()
		with at(f"{self.day_from_now(WEEK_AFTER)} 09:00"), self.set_user(self.manager):
			text = answer(lambda: run(REPORT))
		for word in ("Zebrafish", "Mia", self.mia.name, self.visit.name, self.medicines[0].name):
			with self.subTest(word):
				self.assertNotIn(word, text)

	def test_a_switch_that_is_off_has_no_row(self):
		self.make_everything_open()
		self.set_switch("enable_health_center", 0)
		set_payment_mode("Free")
		found = {row[0] for row in self.get_rows()}
		self.assertEqual(found, {"Still at camp", "Incident", "Application", "Gate"})

	def test_nobody_else_opens_it(self):
		users = {"a guest": "Guest", "a parent": make_user("Camp Family")}
		for role in {*APP_ROLES, *DESK_ROLES} - {"Camp Manager"}:
			users[role] = make_user("Camp Family")
			frappe.get_doc("User", users[role]).add_roles(role)
		for who, user in users.items():
			with self.subTest(who):
				self.assertRaises(frappe.PermissionError, self.read, user=user)


class TestWhatCounts(SeasonCloseTestCase):
	def setUp(self):
		super().setUp()
		self.close_gate()

	def test_a_confidential_incident_changes_nothing_for_who_may_not_open_it(self):
		def read(user: str) -> str:
			with at(f"{self.day_from_now(WEEK_AFTER)} 09:00"), self.set_user(user):
				return answer(lambda: {**run(REPORT), "execution_time": None})

		self.call(self.manager, make_incident, self.ben.name, event=self.week.name)
		before = read(self.manager)
		self.call(self.users[NURSE], make_incident, self.mia.name, event=self.week.name, is_confidential=1)
		self.assertEqual(read(self.manager), before)

		frappe.get_doc("User", self.manager).add_roles("Camp Safeguarding")
		self.assertEqual(len(self.get_rows()), 2)

	def test_an_empty_report_says_nothing_of_a_confidential_incident(self):
		self.call(self.users[NURSE], make_incident, self.mia.name, event=self.week.name, is_confidential=1)
		report = self.read()
		self.assertEqual((report["result"], report["message"]), ([], NOTHING_LEFT))

	def test_an_incident_without_a_camp_week_counts_by_its_day(self):
		self.call(self.manager, make_incident, self.ben.name)
		self.assertEqual(self.get_rows(), [("Incident", f"Injury on {format_date(nowdate())}", None)])
		season = get_season(add_days(get_season(getdate())[0], -1))[0]
		self.make_running_week("Old Week", -300, -295)
		self.assertEqual(self.get_rows(season=str(season)), [])

	def test_the_gate_of_a_secretary_and_of_who_comes_again_stays(self):
		secretary, helper, next_week = (make_person(name, 30) for name in ("Tirzah", "Omar", "Levi"))
		login = self.give_login(secretary, "Camp Office")
		frappe.get_doc("User", login).add_roles("Camp Gate")
		for person in (helper, next_week):
			self.give_login(person, "Camp Gate Volunteer")
		rows = [
			("Gate", f"{name} Testfamily can still check campers in and out", None)
			for name in ("Levi", "Omar")
		]
		self.assertEqual(self.get_rows(), rows)

		later = self.make_running_week("Next Year", 300, 305)
		place = make_registration(later, next_week, selection="Lifeguard")
		self.assertEqual(self.get_rows(), rows[1:])
		place.db_set("status", "Cancelled")
		self.assertEqual(self.get_rows(), rows)

		frappe.db.set_value("User", helper.reload().user, "enabled", 0)
		self.assertEqual(self.get_rows(), rows[:1])

	def test_during_the_season_only_what_is_left_of_a_camp_week_that_is_over(self):
		"""Applications and the gate are at work until the last camp week is over."""
		self.assertEqual(self.read(days=0)["message"], "No camp week is over yet.")
		make_application(make_person("Omar", 30))
		self.give_login(make_person("Levi", 30), "Camp Gate Volunteer")
		first = self.make_running_week("First Week", -9, -3)
		for registration in (self.register(make_person("Joash", 12), first), self.bens):
			make_check_in(registration)
		self.assertEqual(self.get_rows(days=0), [("Still at camp", "Joash Testfamily", first.name)])
		# Also on the last day.
		self.assertEqual(len(self.get_rows(days=4)), 1)
		found = [row[0] for row in self.get_rows(days=5)]
		self.assertEqual(found, ["Still at camp", "Still at camp", "Application", "Gate"])

	def test_an_application_counts_that_was_sent_until_the_last_day_of_camp(self):
		"""Also one of the autumn before, when a season starts in January. A later one is for the next summer."""
		application = make_application(make_person("Omar", 30))
		self.assertEqual([row[0] for row in self.get_rows()], ["Application"])
		last_day = self.week.end_date
		for day, is_there in (
			(add_days(get_season(getdate())[0], -60), True),
			(f"{last_day} 23:59:00", True),
			(add_days(last_day, 1), False),
		):
			with self.subTest(day):
				application.db_set("creation", day)
				self.assertEqual(bool(self.get_rows()), is_there)
		application.db_set({"creation": nowdate(), "stage": "Hired"})
		self.assertEqual(self.get_rows(), [])

	def test_an_empty_season_says_what_it_is_empty_of(self):
		season = str(self.week.start_date)
		for days, note in (
			(-10, "No camp week of this season is over yet."),
			(0, "No camp week of this season is over yet."),
			(WEEK_AFTER, NOTHING_LEFT),
		):
			with self.subTest(days):
				self.assertEqual(self.read(days, season=season)["message"], note)
		self.make_running_week("First Week", -9, -3)
		left = "Nothing is left for you to close of the camp weeks that are over."
		self.assertEqual(self.read(days=0, season=season)["message"], left)

	def test_an_empty_season_names_the_one_before_it_that_has_something(self):
		"""Such as after a retreat in October, the first camp week of a new season."""
		old = self.make_running_week("Old Week", -360, -355)
		link = f'<a class="text-underline" href="/desk/query-report/Camp%20Season%20Close?season={get_season(old.start_date)[0]}">'
		self.assertEqual(self.read()["message"], NOTHING_LEFT)
		# Nobody learns of what the reader may not open.
		self.call(self.users[NURSE], make_incident, self.mia.name, event=old.name, is_confidential=1)
		self.assertEqual(self.read()["message"], NOTHING_LEFT)

		self.call(self.manager, make_incident, self.ben.name, event=old.name)
		year = getdate(old.start_date).year
		self.assertRegex(
			self.read()["message"], rf"^{NOTHING_LEFT} {re.escape(link)}Still open in {year}.*: 1</a>$"
		)
		# Also when the new season has something itself.
		self.call(self.manager, make_incident, self.mia.name, event=self.week.name)
		self.assertRegex(self.read()["message"], rf"^{re.escape(link)}Still open in {year}.*: 1</a>$")
		# Not in a season before it.
		self.make_running_week("Older Week", -720, -715)
		older = str(add_days(self.today, -720))
		self.assertEqual(self.read(season=older)["message"], NOTHING_LEFT)

	def test_an_older_season_has_its_own_things_and_not_the_gate_of_today(self):
		self.give_login(make_person("Levi", 30), "Camp Gate Volunteer")
		old = self.make_running_week("Old Week", -360, -355)
		self.call(self.manager, make_incident, self.ben.name, event=old.name)
		season = get_season(getdate(old.start_date))[0]
		self.assertEqual([row[0] for row in self.get_rows(season=str(season))], ["Incident"])
		self.assertEqual([row[0] for row in self.get_rows()], ["Gate"])
		# Nobody takes the gate away from who stands there today.
		self.make_running_week("Next Year", 300, 305)
		for day, rows in ((298, ["Gate"]), (299, []), (305, [])):
			with self.subTest(day):
				self.assertEqual([row[0] for row in self.get_rows(day)], rows)
		# After a retreat in the new season, which has another camp week to come, they are still at the old one.
		self.make_running_week("Retreat", 200, 202)
		new = str(self.day_from_now(200))
		self.assertEqual([row[0] for row in self.get_rows(210, season=str(self.week.start_date))], ["Gate"])
		self.assertEqual(self.get_rows(210, season=new), [])
		self.assertIn(": 1</a>", self.read(210)["message"])
		self.assertEqual([row[0] for row in self.get_rows(310, season=new)], ["Gate"])
		# Any day of the season names it.
		self.assertEqual(len(self.get_rows(season=str(old.start_date))), 1)
