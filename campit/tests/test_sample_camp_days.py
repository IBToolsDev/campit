# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The two running weeks of the sample camp: each job finds its work there, at any time of the day."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, get_datetime, getdate, now_datetime, nowdate

from campit.arrive import find_arrivals
from campit.cabin_life import get_cabin
from campit.cmp_camp.cabins import get_board, get_schedule
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_health.arrivals import get_arrivals
from campit.cmp_health.med_pass import get_pass, write_missed_doses
from campit.cmp_health.sheets import get_signs
from campit.cmp_health.visits import get_visits
from campit.decisions import get_decisions
from campit.depart import find_departures
from campit.home import get_home
from campit.setup import sample_data
from campit.setup.sample_camp_days import DAYS, NIGHTS
from campit.staff_app import get_staff_app
from campit.tests.clock import at
from campit.today import get_today

# What says when something happened. All of it lies behind the camp.
HAPPENED = {
	"Cmp Check In": ("arrived_on", "collected_at"),
	"Cmp Medication": ("accepted_on",),
	"Cmp Medication Dose": ("given_on",),
	"Cmp Health Visit": ("visit_on", "parent_contacted_on"),
	"Cmp Incident": ("occurred_on",),
	"Cmp Decision": ("decided_on",),
}


def prepare_site() -> None:
	"""The sample camp leaves the switches of the site and its nurses as they are."""
	frappe.db.set_single_value("Cmp Settings", "enable_health_center", 1)
	frappe.clear_document_cache("Cmp Settings")
	frappe.db.delete("Has Role", {"role": "Camp Health", "parenttype": "User"})


class TestAnyTime(IntegrationTestCase):
	"""Each test makes its own sample camp."""

	def setUp(self):
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		prepare_site()
		sample_data.delete_all_data()

	def make(self) -> dict[str, str]:
		sample_data.create_sample_data()
		return sample_data.get_login_users()

	def test_the_camp_is_at_work_at_any_time_of_the_day(self):
		for clock in ("00:05", "23:55"):
			with self.subTest(clock), at(f"{add_days(nowdate(), 1)} {clock}"):
				self.check_the_camp(self.make())
				sample_data.delete_all_data()

	def check_the_camp(self, users: dict[str, str]):
		with self.set_user(users["director"]):
			today = get_today()
		red = {row["kind"]: [who["name"] for who in row["rows"]] for row in today["red"]}
		self.assertEqual(red, {"not_released": ["John Judea"], "checks": ["Dorcas Joppa"]})
		counts = {row["key"]: row["count"] for row in today["numbers"]}
		self.assertEqual((counts["health_center"], counts["missed_doses"], counts["left"]), (1, 2, 1))
		self.assertEqual((counts["campers"], counts["staff"], counts["to_come"]), (21, 3, 3))

		with self.set_user(users["nurse"]):
			late = [(row["recorded"] or {}).get("status") for row in get_pass()["late"]]
			self.assertEqual([row["status"] for row in get_visits()["open"]], ["Open"])
			self.assertIn("Mark Jerusalem", {row["name"] for row in get_arrivals()["people"].values()})
		self.assertCountEqual(late, ["Missed", None])

		with self.set_user(users["counselor"]):
			[week] = get_cabin()["weeks"]
			self.assertEqual(len(get_decisions()), 1)
		places = [camper["place"] for camper in week["campers"]]
		self.assertEqual((week["title"], week["cabin"], len(places)), (NIGHTS, "Eagle", 11))
		self.assertEqual(places.count("here"), 10)
		self.check_moments()

	def check_moments(self):
		"""Nothing has happened that lies in the future, and nothing before the camp week."""
		first = getdate(frappe.db.get_value("Cmp Session", {"title": NIGHTS}, "start_date"))
		running = {"event.title": ("in", (NIGHTS, DAYS))}
		for doctype, fields in HAPPENED.items():
			rows = frappe.get_all(doctype, filters=running, fields=fields)
			self.assertTrue(rows, doctype)
			for row in rows:
				for field, moment in row.items():
					if moment:
						self.assertLessEqual(get_datetime(moment), now_datetime(), f"{doctype} {field}")
						self.assertGreaterEqual(getdate(moment), first, f"{doctype} {field}")

	def test_the_sample_parent_has_a_code_when_the_camp_uses_codes(self):
		frappe.db.set_single_value("Cmp Settings", "security_codes", 1)
		users = self.make()
		with self.set_user(users["parent"]):
			codes = [card["pickup_code"] for card in get_home()["cards"] if card["session_title"] == DAYS]
		self.assertEqual([len(code or "") for code in codes], [4])

	def test_the_sample_camp_comes_right_after_the_setup(self):
		"""The setup of a camp changes the times of the passes on the same day."""
		frappe.get_doc("Cmp Settings").update({"breakfast_time": "07:15"}).save()
		self.check_the_camp(self.make())

	def test_a_cabin_of_the_camp_with_the_same_name_stays(self):
		make_cabin(room_name="Eagle", capacity=3)
		self.make()
		self.assertEqual(frappe.db.get_value("Cmp Cabin", "Eagle", "capacity"), 3)
		week = {"event.title": NIGHTS, "attendee_name": "Timothy Lystra"}
		self.assertEqual(frappe.db.get_value("Cmp Registration", week, "cabin"), "Eagle 2")


class TestEachJob(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		prepare_site()
		sample_data.delete_all_data()
		sample_data.create_sample_data()
		cls.users = sample_data.get_login_users()

	def test_each_job_has_its_work(self):
		users = self.users
		jobs = {
			"director": ["Gate", "Nurse", "Director"],
			"nurse": ["Nurse"],
			"counselor": ["Counselor"],
			"gate": ["Gate"],
		}
		for login, expected in jobs.items():
			with self.subTest(login), self.set_user(users[login]):
				app = get_staff_app()
				self.assertEqual((app["jobs"], app["message"]), (expected, None))

	def test_the_gate_finds_a_family_that_comes_one_that_goes_and_one_with_a_red_stop(self):
		users = self.users
		with self.set_user(users["gate"]):
			[ramah] = find_arrivals(search="Ramah")["cards"]
			[kadesh] = find_departures(search="Kadesh")["cards"]
			[jerusalem] = find_departures(search="Jerusalem")["cards"]
			[bus] = find_departures(search="Hope Fellowship")["cards"]
		self.assertEqual([person["here"] for person in ramah["people"]], [None] * 3)
		samuel = next(person for person in ramah["people"] if person["first_name"] == "Samuel")
		self.assertEqual(samuel["missing"], ["Health form"])
		jemimah = next(person for person in ramah["people"] if person["first_name"] == "Jemimah")
		self.assertEqual((jemimah["why"], jemimah["nurse"]), (None, "Please go to the nurse with 1 medicine"))
		self.assertEqual([person["stops"] for person in kadesh["people"]], [[], []])
		self.assertIn("gray beard", frappe.as_json(jerusalem["people"][0]["stops"]))
		self.assertEqual((bus["kind"], len(bus["people"])), ("group", 4))

	def test_a_camper_of_the_cabin_has_a_birthday_today(self):
		with self.set_user(self.users["counselor"]):
			[week] = get_cabin()["weeks"]
		jonathan = next(camper for camper in week["campers"] if camper["first_name"] == "Jonathan")
		self.assertEqual((str(jonathan["birthday"]), jonathan["age"]), (nowdate(), 10))

	def test_the_office_places_the_late_family_and_the_counselor_reads_the_day(self):
		users = self.users
		week = frappe.db.get_value("Cmp Session", {"title": NIGHTS})
		with self.set_user(users["director"]):
			board = get_board(week)
		waiting = {person["name"] for person in board["people"] if not person["cabin"]}
		self.assertEqual(waiting, {"Samuel Ramah", "Jemimah Ramah", "Joel Ramah"})
		with self.set_user(users["counselor"]):
			lines = get_schedule(week, nowdate())
		texts = [line["description"] for line in lines]
		self.assertIn("Swimming", texts)
		self.assertNotIn("Field Games", texts)
		self.assertEqual(len([line for line in lines if line["audience"] == "Cabin"]), 2)

	def test_the_nurse_signed_the_medicine_sheets(self):
		weeks = set(frappe.get_all("Cmp Session", {"title": ("in", (NIGHTS, DAYS))}, pluck="name"))
		self.assertEqual(get_signs(weeks), {self.users["nurse"]: "LA"})

	def test_the_late_dose_is_the_only_one_that_nobody_wrote_down(self):
		missed = {"status": "Missed"}
		self.assertEqual(frappe.db.count("Cmp Medication Dose", missed), 1)
		# The job commits, and would keep what this test makes.
		with at(add_to_date(now_datetime(), hours=5)), patch.object(frappe.db, "commit"):
			write_missed_doses()
		self.assertEqual(frappe.db.count("Cmp Medication Dose", missed), 2)
