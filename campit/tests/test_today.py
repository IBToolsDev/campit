# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Today: each number agrees with its list and with its card, what is red stands first, and no health fact is in it."""

from unittest.mock import patch

import frappe
from frappe.desk.desktop import get_desktop_page
from frappe.model.document import Document

from campit import today
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.required_forms import MISSING
from campit.cmp_camp.stays import NEXT_WEEK
from campit.cmp_health.med_pass import get_pass
from campit.cmp_health.test_medicines import HealthTestCase
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, HEALTH_ROLE, NURSE
from campit.cmp_staff.test_duty import NOT_OPEN, make_check
from campit.payment_mode import PAY_AT_CAMP
from campit.tests.clock import at
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_household, make_person
from campit.tests.test_navigation import keep_payment_mode, set_payment_mode
from campit.today import HEALTH_CARDS, INCIDENT, REGISTRATION, get_today

# The cards that lead to a list, and the number of Today that each one shows.
CARDS = {
	"campers": today.get_campers_card,
	"staff": today.get_staff_card,
	"to_come": today.get_to_come_card,
	"came": today.get_came_card,
	"to_leave": today.get_to_leave_card,
	"left": today.get_left_card,
}
HEALTH = {"health_center": today.get_health_center_card, "missed_doses": today.get_missed_doses_card}


class TodayTestCase(HealthTestCase):
	"""Anna has a place in the running camp week, and it is half past nine unless a test says more."""

	def setUp(self):
		# Only what the test makes counts, whatever the site has.
		for doctype in (REGISTRATION, INCIDENT, "Cmp Medication"):
			frappe.db.delete(doctype)
		super().setUp()
		keep_payment_mode(self)
		set_payment_mode("Free")
		self.director = self.users[DIRECTOR]
		others = {"role": HEALTH_ROLE, "parent": ("!=", self.users[NURSE])}
		frappe.db.delete("Has Role", others)

	def look(self, time: str = "09:30") -> dict:
		with at(self.moment(time)):
			return self.call(self.director, get_today)

	def get_numbers(self, time: str = "09:30") -> dict[str, dict]:
		return {number["key"]: number for number in self.look(time)["numbers"]}

	def get_names(self, time: str = "09:30") -> dict[str, list[str]]:
		"""{key: the names of its list}, without the lists of another kind and those that are empty."""
		numbers = self.get_numbers(time).items()
		return {
			key: [row["name"] for row in number["rows"]]
			for key, number in numbers
			if number["rows"] and "name" in number["rows"][0]
		}

	def get_red(self, time: str = "09:30") -> list[tuple[str, list[str]]]:
		return [
			(red["kind"], [row.get("name") or row["incident_type"] for row in red["rows"]])
			for red in self.look(time)["red"]
		]

	def name(self, first_name: str) -> str:
		return f"{first_name} Testfamily"

	def visit(self, person: str, **values) -> None:
		visit = {"doctype": "Cmp Health Visit", "person": person, "event": self.week.name}
		with at(self.moment("09:30")):
			frappe.get_doc(
				{**visit, "complaint": "Zebrafish", "visit_on": self.moment("08:30"), **values}
			).insert()


class TestNumbers(TodayTestCase):
	def test_only_a_camp_manager_reads_it(self):
		self.assert_only(DIRECTOR, get_today)
		# A Camp Manager has no camp week to look after now.
		frappe.db.delete(REGISTRATION)
		frappe.db.set_value(
			"Cmp Session", {"name": ("!=", "")}, {"start_date": self.day(-9), "end_date": self.day(-8)}
		)
		self.assert_refused(self.director, NOT_OPEN, get_today)

	def test_a_day_in_the_middle_of_a_camp_week(self):
		"""Anna came on the first day, Ben came this morning, and Mia went home for good."""
		self.arrive(days=-2)
		self.arrive(self.make_camper("Ben"))
		mias = self.arrive(self.make_camper("Mia"), days=-2)
		self.arrive(self.place, days=-2)
		self.release(mias, "09:00")
		self.assertEqual(
			self.get_names(),
			{
				"campers": [self.name("Anna"), self.name("Ben")],
				"staff": [self.name("Micah")],
				"came": [self.name("Ben")],
				"left": [self.name("Mia")],
			},
		)
		numbers = self.get_numbers()
		self.assertEqual(
			{key: number["count"] for key, number in numbers.items()},
			{
				**dict.fromkeys(("to_come", "to_leave", "incidents", "forms_missing"), 0),
				**{"campers": 2, "staff": 1, "came": 1, "left": 1, "health_center": 0, "missed_doses": 0},
			},
		)

	def test_what_a_list_says_about_somebody(self):
		cabin = make_cabin(room_name="Eagle Nest").name
		self.anna.db_set("cabin", cabin)
		self.arrive()
		self.arrive(self.place)
		numbers = self.get_numbers()
		camper = {
			"name": self.name("Anna"),
			"position": None,
			"cabin": cabin,
			"session_title": "Junior Week",
			"is_staff": False,
			"at": self.moment("07:00"),
		}
		self.assertEqual(numbers["campers"]["rows"], [camper])
		staff = {
			**camper,
			"name": self.name("Micah"),
			"position": "Counselor",
			"cabin": None,
			"is_staff": True,
		}
		self.assertEqual(numbers["staff"]["rows"], [staff])

	def test_the_first_and_the_last_day_of_a_camp_week(self):
		first = self.make_running_week("Family Week", 0, 3)
		self.make_camper("Ben", first)
		self.arrive(self.make_camper("Mia", first))
		last = self.make_running_week("Teen Week", -5, 0)
		self.arrive(self.make_camper("Noah", last), days=-5)
		names = self.get_names()
		self.assertEqual(names["to_come"], [self.name("Ben")])
		self.assertEqual(names["to_leave"], [self.name("Noah")])

	def test_everyone_at_a_day_camp_comes_and_leaves_today(self):
		week = self.make_running_week("Day Camp", session_type="Day Camp Week")
		yesterdays = self.arrive(self.make_camper("Ben", week), days=-1)
		self.release(yesterdays, "16:00", days=-1)
		self.arrive(self.make_camper("Mia", week))
		self.arrive(self.make_camper("Noah", week), days=-1)
		names = self.get_names()
		self.assertEqual(names["to_come"], [self.name("Ben"), self.name("Noah")])
		self.assertEqual(names["to_leave"], [self.name("Mia")])
		self.assertEqual(self.get_red(), [("not_released", [self.name("Noah")])])

	def test_who_did_not_leave_at_the_gate_has_not_left(self):
		"""An arrival that was undone, and a camper who stays for the next camp week."""
		self.arrive().save_by_code(status=UNDONE)
		stayed = self.arrive(self.make_camper("Ben"), days=-2)
		stayed.save_by_code(status=RELEASED, collected_at=self.moment("09:00"), notes=NEXT_WEEK)
		numbers = self.get_numbers()
		self.assertEqual([numbers[key]["count"] for key in ("came", "left")], [0, 0])

	def test_each_card_has_the_number_and_the_list_of_today(self):
		first = self.make_running_week("Family Week", 0, 3)
		for name in ("Ben", "Mia"):
			self.make_camper(name, first)
		day_camp = self.make_running_week("Day Camp", session_type="Day Camp Week")
		# Left open yesterday, so he counts for nothing.
		self.arrive(self.make_camper("Noah", day_camp), days=-1)
		self.arrive(self.make_camper("Ella", day_camp))
		self.arrive()
		self.arrive(self.place)
		self.release(self.arrive(self.make_camper("Lily")), "08:00")
		numbers = self.get_numbers()
		for key, card in CARDS.items():
			with self.subTest(key), at(self.moment("09:30")):
				found = self.call(self.director, card)
				self.assertEqual(found["value"], numbers[key]["count"])
				self.assertGreater(found["value"], 0)
				doctype = found["route"][1]
				name = "attendee_name" if doctype == REGISTRATION else "registration.attendee_name"
				with self.set_user(self.director):
					listed = frappe.get_list(
						doctype, found["route_options"], [f"{name} as name"], pluck="name"
					)
				self.assertCountEqual(listed, [row["name"] for row in numbers[key]["rows"]])

	def test_a_card_of_an_empty_day_leads_to_an_empty_list(self):
		for key, card in CARDS.items():
			with self.subTest(key):
				found = self.call(self.director, card)
				self.assertEqual(found["value"], 0)
				self.assertEqual(frappe.get_all(found["route"][1], found["route_options"]), [])

	def test_the_cards_are_for_those_who_may_read_the_list(self):
		for job in (COUNSELOR, GATE, NURSE):
			for key, card in {**CARDS, **HEALTH}.items():
				# A nurse opens the registrations.
				if (job, key) == (NURSE, "to_come"):
					continue
				with self.subTest(f"{job} {key}"), self.assertRaises(frappe.PermissionError):
					self.call(self.users[job], card)

	def test_many_campers_need_no_more_questions_to_the_database_than_one(self):
		def count_queries() -> int:
			with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
				self.look()
			return sql.call_count

		self.arrive()
		self.arrive(self.place)
		make_incident(self.person)
		count_queries()
		one = count_queries()
		for name in ("Ben", "Mia", "Noah"):
			registration = self.make_camper(name)
			self.arrive(registration)
			make_incident(registration.attendee)
		self.assertEqual(count_queries(), one)


class TestFormsAndMoney(TodayTestCase):
	def test_what_is_missing_for_the_camp_week_that_starts_next(self):
		coming = self.make_running_week("Family Week", 7, 12)
		later = self.make_running_week("Teen Week", 14, 19)
		beside = self.make_running_week("Craft Week", 7, 12)
		for name, week, status in (
			("Ben", coming, MISSING),
			("Mia", coming, "Complete"),
			("Noah", beside, MISSING),
			("Lily", later, MISSING),
		):
			self.make_camper(name, week).db_set("forms_status", status)
		self.anna.db_set("forms_status", MISSING)
		make_registration(coming, make_person("Paul", 30), selection="Counselor").db_set(
			"forms_status", MISSING
		)
		self.assertEqual(
			self.get_numbers()["forms_missing"]["rows"],
			[
				{"name": self.name("Ben"), "session_title": "Family Week"},
				{"name": self.name("Noah"), "session_title": "Craft Week"},
			],
		)

	def test_a_camp_week_counts_on_its_first_day_too(self):
		week = self.make_running_week("Family Week", 0, 5)
		self.make_running_week("Teen Week", 7, 12)
		self.make_camper("Ben", week).db_set("forms_status", MISSING)
		self.assertEqual(self.get_names()["forms_missing"], [self.name("Ben")])

	def test_the_families_at_camp_who_owe_money(self):
		keep_currency(type(self))
		annas, bens = make_household("Reed", {self.person: "Child"}), make_household("Cole", {})
		self.anna.db_set("household", annas.name)
		at_home = self.make_camper("Ben", household=bens.name)
		for registration in (self.anna, at_home):
			registration.db_set({"price": 150, "amount_due": 150})
		self.arrive()
		self.assertNotIn("balances", self.get_numbers())

		take_payments(PAY_AT_CAMP)
		[row] = self.get_numbers()["balances"]["rows"]
		self.assertEqual(row, {"name": annas.family_name, "household": annas.name, "balance": 150})
		self.anna.db_set({"price": 0, "amount_due": 0})
		self.assertEqual(self.get_numbers()["balances"]["count"], 0)


class TestRed(TodayTestCase):
	def test_a_quiet_morning_has_no_red_line(self):
		self.arrive()
		self.assertEqual(self.look()["red"], [])

	def test_an_urgent_incident_stands_first(self):
		cabin = make_cabin().name
		self.anna.db_set("cabin", cabin)
		self.arrive()
		self.checks[COUNSELOR].delete(force=True)
		with self.set_user(self.users[DIRECTOR]):
			values = {"severity": "Urgent", "event": self.week.name, "occurred_on": self.moment("08:05")}
			persons = [
				{"person": self.person},
				{"person_name": "A hiker"},
				{"person_name": "Paul", "role": "Witness"},
			]
			urgent = make_incident(**values, persons=persons)
		urgent.db_set("reported_by", self.users[COUNSELOR])
		minor = make_incident(self.person, severity="Minor", occurred_on=self.moment("08:30"))
		make_incident(self.person, severity="Urgent", is_confidential=1)
		make_incident(self.person, severity="Urgent").db_set("status", "Closed")

		answer = self.look()
		self.assertEqual([red["kind"] for red in answer["red"]], ["incident", "checks"])
		line = {
			"incident": urgent.name,
			"incident_type": "Injury",
			"is_urgent": True,
			"people": [{"name": self.name("Anna"), "cabin": cabin}, {"name": "A hiker", "cabin": None}],
			"reporter": self.name("Micah"),
			"at": self.moment("08:05"),
		}
		self.assertEqual(answer["red"][0]["rows"], [line])
		[incidents] = [number for number in answer["numbers"] if number["key"] == "incidents"]
		self.assertEqual([row["incident"] for row in incidents["rows"]], [minor.name, urgent.name])

	def test_who_is_still_here_after_the_camp_week(self):
		"""The staff in a line of its own, so that no child is lost among them."""
		over = self.make_running_week("Teen Week", -8, -3)
		with at(self.moment("07:00", -8)):
			ben = self.make_camper("Ben", over)
			staff = make_registration(over, make_person("Paul", 30), selection="Lifeguard")
		self.arrive(ben, days=-8)
		self.arrive(staff, days=-8)
		make_check(staff.attendee, self.check_type, days=-30)
		self.assertEqual(
			self.get_red(), [("still_here", [self.name("Ben")]), ("staff_still_here", [self.name("Paul")])]
		)
		# They count for the kitchen until then.
		self.assertEqual(self.get_numbers()["campers"]["count"], 1)

	def test_staff_on_duty_without_their_checks(self):
		self.checks[COUNSELOR].delete(force=True)
		self.checks[NURSE].delete(force=True)
		[red] = self.look()["red"]
		self.assertEqual(
			red,
			{
				"kind": "checks",
				"rows": [
					{"name": self.name("Micah"), "position": "Counselor", "session_title": "Junior Week"},
					{"name": self.name("Phoebe"), "position": "Nurse", "session_title": None},
				],
			},
		)


class TestHealth(TodayTestCase):
	def test_no_word_from_the_health_center_and_no_word_of_a_report(self):
		self.arrive()
		self.make_copy(at_breakfast=1, reason="Zebrafish")
		self.visit(self.person)
		make_incident(self.person)
		text = frappe.as_json(self.look())
		for word in ("Cetirizine", "Zebrafish", "tablet", "waterfront", "Fell"):
			self.assertNotIn(word, text)

	def test_a_camper_in_the_health_center_has_a_name_and_the_staff_only_a_number(self):
		self.arrive()
		self.arrive(self.place)
		self.visit(self.person)
		self.visit(self.place.attendee)
		number = self.get_numbers()["health_center"]
		self.assertEqual((number["count"], [row["name"] for row in number["rows"]]), (2, [self.name("Anna")]))

	def test_the_missed_doses_are_the_late_ones_of_the_med_pass_without_a_name(self):
		self.arrive(days=-1)
		self.make_copy(at_breakfast=1, first_dose_on=self.moment("06:00", -1))
		for time in ("07:30", "09:30", "20:30"):
			with self.subTest(time), at(self.moment(time)):
				late = self.nurse_does(get_pass)["late"]
				number = self.get_numbers(time)["missed_doses"]
				self.assertEqual(number, {"key": "missed_doses", "count": len(late), "rows": None})
				self.assertEqual(self.call(self.director, HEALTH["missed_doses"])["value"], len(late))
		self.assertGreater(len(late), 0)

	def test_a_camp_without_a_health_center_has_no_number_and_no_card(self):
		def get_cards(user: str) -> set[str]:
			with self.set_user(user):
				frappe.local.request_cache.clear()
				page = get_desktop_page(frappe.as_json({"name": "Camp", "title": "Camp", "public": 1}))
				# Frappe 17 shows no card at all to some of them.
				may_list = frappe.has_permission("Number Card")
				names = {"name": ("in", (*HEALTH_CARDS, "Camp Campers at Camp"))}
				listed = frappe.get_list("Number Card", names, pluck="name") if may_list else []
			shown = {card.number_card_name for card in page["number_cards"]["items"]}
			self.assertEqual(shown & {*HEALTH_CARDS, "Camp Campers at Camp"}, set(listed))
			return set(listed)

		self.assertEqual(get_cards(self.director), {*HEALTH_CARDS, "Camp Campers at Camp"})
		frappe.get_doc("User", self.users[GATE]).add_roles("Camp Safeguarding")
		self.assertTrue(get_cards(self.users[GATE]).isdisjoint(HEALTH_CARDS))
		self.set_switch("enable_health_center", 0)
		self.assertTrue(self.get_numbers().keys().isdisjoint(HEALTH))
		self.assertEqual(get_cards(self.director), {"Camp Campers at Camp"})
