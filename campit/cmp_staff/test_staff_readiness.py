# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The staff checks among what someone still needs before camp, in the web app and on the registration. Nobody who is not
cleared reads anywhere that everything is done.
"""

from unittest.mock import patch

import frappe
from frappe.desk.query_report import run
from frappe.model.rename_doc import rename_doc
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_camp.audiences import get_unready
from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.readiness import get_items, refresh_everyone, save_summaries
from campit.cmp_camp.recipients import get_readers
from campit.cmp_camp.test_readiness import get_onload
from campit.cmp_camp.test_staff import StaffTestCase
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.cmp_staff.clearance import is_cleared
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import (
	CHECK_TYPE,
	make_type,
)
from campit.family import get_family, save_person
from campit.forms_page import get_forms
from campit.health_form import get_health_form
from campit.home import get_home
from campit.staff_applications import get_staff_page
from campit.tests.people import make_person, make_user

FORMS_STATUS, MISSING_ITEMS = "Camp Forms Status", "Camp Missing Items"


class ReadinessTestCase(StaffTestCase):
	"""Micah is a counselor in a camp week that ends in 35 days. All staff need the check *type*, and nothing else."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		self.type = make_type().name
		self.week = self.make_staff_week(health_form_needed="Not Needed")
		[self.place] = self.add(self.micah, self.week)

	def check(self, status: str = "Cleared", days: int = -30, check_type: str | None = None, **values):
		return make_check(self.micah.name, check_type or self.type, status, days, **values)

	def get_states(self, registration: str | None = None) -> dict[str, str]:
		return {item["label"]: item["state"] for item in get_items(registration or self.place)}

	def get_summary(self, registration: str | None = None) -> tuple[str | None, str | None]:
		return frappe.db.get_value(
			"Cmp Registration", registration or self.place, ["forms_status", "missing_items"]
		)


class TestItems(ReadinessTestCase):
	def test_the_state_of_a_check_is_the_first_that_fits(self):
		self.assertEqual(self.get_states(), {self.type: "Missing"})
		for state, status, days, values in (
			("Waiting", "Requested", 0, {}),
			("Waiting", "Pending", 0, {}),
			("Done", "Cleared", -9, {}),
			("Expired", "Cleared", -8, {"expires_on": add_days(nowdate(), 34)}),
			("Expired", "Expired", -7, {}),
			("Call the Camp", "Not Cleared", -6, {}),
			("Call the Camp", "Requested", 0, {}),
			("Done", "Cleared", -5, {"expires_on": add_days(nowdate(), 35)}),
		):
			with self.subTest(status=status, days=days):
				# The one before it was asked for only.
				frappe.db.delete("Cmp Background Check", {"status": ("in", ("Requested", "Pending"))})
				self.check(status, days, **values)
				self.assertEqual(self.get_states(), {self.type: state})

	def test_an_item_opens_nothing_and_has_no_day(self):
		[item] = get_items(self.place)
		self.assertEqual(
			{key: item[key] for key in ("key", "kind", "opens", "due_on", "note", "response", "form")},
			{
				"key": f"check {self.type}",
				"kind": "Check",
				**dict.fromkeys(("opens", "due_on", "note", "response", "form")),
			},
		)
		self.assertTrue(item["blocks_check_in"] and item["is_confidential"])

	def test_a_not_cleared_background_check_stands_there_although_nobody_needs_it(self):
		self.check()
		other = make_type(required_for="Not Required")
		off = make_type()
		training = make_type(required_for="Not Required", kind="Training").name
		frappe.db.set_value(CHECK_TYPE, off.name, "is_active", 0)
		for check_type in (other.name, off.name, training):
			self.check("Not Cleared", check_type=check_type)
		self.assertEqual(
			self.get_states(), {self.type: "Done", other.name: "Call the Camp", off.name: "Call the Camp"}
		)

	def test_a_junior_counselor_needs_no_check_for_adults_and_no_pickup_list(self):
		adults = make_type(adults_only=1).name
		week = self.make_staff_week(
			"Day Camp", session_type="Day Camp Week", health_form_needed="Every Camper"
		)
		tim = self.make_member("Tim", 16, "Child")
		[junior] = self.add(tim, week, confirmed=["under_age"])
		[adult] = self.add(self.micah, week)
		self.assertEqual(self.get_states(junior), {"Health form": "Missing", self.type: "Missing"})
		self.assertEqual(
			self.get_states(adult), {"Health form": "Missing", self.type: "Missing", adults: "Missing"}
		)
		make_check(tim.name, adults, "Not Cleared", -1)
		self.assertEqual(self.get_states(junior)[adults], "Call the Camp")

	def test_a_camper_has_none(self):
		camper = make_registration(self.week, self.anna, selection="Camper").name
		make_check(self.anna.name, self.type, "Not Cleared", -1)
		self.assertEqual(self.get_states(camper), {})
		self.assertEqual(self.get_summary(camper), ("Complete", None))


class TestSummary(ReadinessTestCase):
	def test_a_registration_says_staff_checks_and_nothing_else(self):
		other = make_type().name
		save_summaries({"name": self.place})
		self.assertEqual(self.get_summary(), ("Missing", "Staff checks"))
		self.check()
		self.assertEqual(self.get_summary(), ("Missing", "Staff checks"))
		check = self.check(check_type=other)
		self.assertEqual(self.get_summary(), ("Complete", None))
		check.update({"status": "Not Cleared"}).save()
		self.assertEqual(self.get_summary(), ("Missing", "Staff checks"))

	def test_a_check_that_goes_to_another_person_changes_both(self):
		peter = make_person("Peter", 40)
		[other] = self.add(peter, self.week)
		check = self.check()
		self.assertEqual((self.get_summary()[0], self.get_summary(other)[0]), ("Complete", "Missing"))
		check.update({"person": peter.name}).save()
		self.assertEqual((self.get_summary()[0], self.get_summary(other)[0]), ("Missing", "Complete"))
		check.delete()
		self.assertEqual(self.get_summary(other)[0], "Missing")

	def test_the_one_who_stays_of_two_people_has_the_checks_of_both(self):
		self.check()
		double = make_person("Micah", 30)
		make_check(double.name, self.type, "Not Cleared", -1)
		self.assertEqual(self.get_summary()[0], "Complete")
		rename_doc("Cmp Person", double.name, self.micah.name, merge=True, force=True)
		self.assertEqual(self.get_summary(), ("Missing", "Staff checks"))

	def test_a_change_of_a_type_queues_the_job(self):
		for field, value, expected in (
			("description", "Ask the insurer.", []),
			("required_for", "Not Required", ["campit_refresh_open"]),
			("is_active", 0, ["campit_refresh_open"]),
		):
			with self.subTest(field), patch("frappe.enqueue") as enqueue:
				frappe.get_doc(CHECK_TYPE, self.type).update({field: value}).save()
				jobs = [call.kwargs.get("job_id") for call in enqueue.call_args_list]
				self.assertEqual([job for job in jobs if job], expected)
		save_summaries({"name": self.place})
		self.assertEqual(self.get_summary(), ("Complete", None))

	def test_nobody_is_reminded_of_a_check(self):
		self.assertEqual(get_unready(self.week.name), [])
		make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		self.assertEqual([subject.person for subject in get_unready(self.week.name)], [self.micah.name])

	def test_only_a_camp_manager_reads_of_checks_on_a_registration(self):
		self.assertEqual(
			[item["kind"] for item in self.call(self.manager, get_onload, self.place)["items"]], ["Check"]
		)
		waiver = make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		with patch(
			"frappe.has_permission", lambda doctype, *args, **kwargs: doctype != "Cmp Background Check"
		):
			items = self.call(self.manager, get_onload, self.place)["items"]
		self.assertEqual([item["label"] for item in items], [waiver.title])

	def test_the_reports_about_forms_name_no_check(self):
		waiver = make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		self.check("Not Cleared")
		for report in (FORMS_STATUS, MISSING_ITEMS):
			with self.subTest(report), self.set_user(self.manager):
				text = frappe.as_json(run(report, filters={"session": self.week.name}))
				self.assertIn(waiver.title, text)
				for word in (self.type, "Call the Camp", "Staff checks"):
					self.assertNotIn(word, text)


class TestBirthDate(ReadinessTestCase):
	"""It decides whether someone needs a check for adults only. So nobody changes their own, and no parent a child's,
	once the camp counts on it.
	"""

	def setUp(self):
		super().setUp()
		self.check()
		self.adults = make_type(adults_only=1).name
		self.sixteen = add_years(nowdate(), -16)

	def is_kept(self, person, user: str) -> bool:
		"""Whether the Family screen of *user* says that only the camp changes the birth date of *person*."""
		family = self.call(user, get_family)
		[shown] = [row for row in (*family["adults"], *family["children"]) if row["name"] == person.name]
		return shown["is_birth_date_kept"]

	def assert_kept(self, person, user: str, *dates: str) -> None:
		"""None of *dates* gets through, and *person* still needs the check for adults."""
		make_check(person.name, self.type)
		before = person.reload().birth_date
		self.assertEqual(self.is_kept(person, user), bool(before))
		for day in dates:
			with self.subTest(day):
				self.assert_refused(
					"please call the camp", self.call, user, save_person, person.name, birth_date=str(day)
				)
				self.assertEqual(person.reload().birth_date, before)
				self.assertFalse(is_cleared(person.name, "Counselor", self.week.end_date))

	def test_a_counselor_without_a_household(self):
		user = self.give_login(self.micah)
		self.assert_kept(self.micah, user, self.sixteen, "", add_years(nowdate(), -40))
		# The rest is theirs, also when a browser sends the date with it.
		same = str(self.micah.reload().birth_date)
		self.call(user, save_person, self.micah.name, birth_date=same, nickname="Mike")
		self.assertEqual(self.micah.reload().nickname, "Mike")

	def test_a_counselor_whom_the_household_calls_a_child(self):
		sam = self.make_member("Sam", 20, "Child", gender="Male")
		self.add(sam, self.week)
		self.assert_kept(sam, sam.user, self.sixteen)

	def test_the_parent_of_a_junior_counselor_who_turns_18_at_camp(self):
		tim = self.make_member("Tim", 17, "Child", gender="Male")
		tim.update({"birth_date": add_days(add_years(self.week.end_date, -18), -2)}).save()
		self.add(tim, self.week, confirmed=["under_age"])
		self.assert_kept(tim, self.give_login(self.mother), add_days(tim.birth_date, 30))

	def test_someone_who_was_placed_without_one_adds_only_that_of_an_adult(self):
		self.micah.reload().update({"birth_date": None}).save()
		user = self.give_login(self.micah)
		self.assert_kept(self.micah, user, self.sixteen)
		self.call(user, save_person, self.micah.name, birth_date=str(add_years(nowdate(), -30)))
		self.assertFalse(is_cleared(self.micah.name, "Counselor", self.week.end_date))

	def test_a_place_that_the_office_can_bring_back_counts_and_one_that_is_over_does_not(self):
		user = self.give_login(self.micah)
		self.call(self.manager, self.get(self.place).cancel, "Ill")
		self.assert_kept(self.micah, user, add_years(nowdate(), -40))
		days = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -1)}
		frappe.db.set_value("Cmp Session", self.week.name, days)
		self.assertFalse(self.is_kept(self.micah, user))
		self.call(user, save_person, self.micah.name, birth_date=str(add_years(nowdate(), -40)))
		self.assertEqual(self.micah.reload().age, 40)

	def test_a_junior_counselor_asks_a_parent_and_the_parent_calls_the_camp(self):
		tim = self.make_member("Tim", 16, "Child", gender="Male")
		self.add(tim, self.week, confirmed=["under_age"])
		born, other_day = tim.birth_date, str(add_years(nowdate(), -15))
		mother = self.give_login(self.mother)
		with self.assertRaisesRegex(frappe.PermissionError, "ask a parent or guardian"):
			self.call(tim.user, save_person, tim.name, birth_date=other_day)
		self.assert_refused(
			"please call the camp", self.call, mother, save_person, tim.name, birth_date=other_day
		)
		self.assertEqual(tim.reload().birth_date, born)
		self.assertTrue(self.is_kept(tim, tim.user) and self.is_kept(tim, mother))
		self.assertFalse(self.is_kept(self.anna, mother), "Anna comes as a camper")

	def test_the_registration_follows_a_change_by_the_office(self):
		tim = self.make_member("Tim", 16, "Child")
		[place] = self.add(tim, self.week, confirmed=["under_age"])
		make_check(tim.name, self.type)
		self.assertEqual(self.get_summary(place), ("Complete", None))
		tim.reload().update({"birth_date": add_years(nowdate(), -20)}).save()
		self.assertEqual(self.get_summary(place), ("Missing", "Staff checks"))
		tim.reload().update({"birth_date": self.sixteen}).save()
		self.assertEqual(self.get_summary(place), ("Complete", None))

	def test_the_registration_follows_the_role_in_the_household(self):
		tim = self.make_member("Tim", 16, "Child")
		[place] = self.add(tim, self.week, confirmed=["under_age"])
		make_check(tim.name, self.type)
		self.household.reload().members[-1].household_role = "Other Adult"
		self.household.save()
		self.assertEqual(self.get_summary(place), ("Missing", "Staff checks"))
		self.household.reload().remove(self.household.members[-1])
		self.household.save()
		self.assertEqual(self.get_summary(place), ("Complete", None))

	def test_the_registration_follows_the_adult_age_of_the_camp(self):
		sam = make_person("Sam", 19)
		[place] = self.add(sam, self.week)
		make_check(sam.name, self.type)
		self.assertEqual(self.get_summary(place), ("Missing", "Staff checks"))
		# The commit of the job would keep what this test makes.
		with self.change_settings("Cmp Settings", adult_age=21), patch.object(frappe.db, "commit"):
			refresh_everyone()
			self.assertEqual(self.get_summary(place), ("Complete", None))


class TestStaffPage(ReadinessTestCase):
	def setUp(self):
		super().setUp()
		self.user = self.give_login(self.micah)

	def test_the_screen_home_and_forms_say_the_same(self):
		self.check("Not Cleared")
		waiver = make_waiver(title="Staff Agreement", needed_for="Every Staff Member")
		page = self.call(self.user, get_staff_page)
		[person] = self.call(self.user, get_forms)["people"]
		[card] = self.call(self.user, get_home)["cards"]
		self.assertEqual(page["items"], person["items"])
		self.assertEqual(
			[(item["label"], item["state"], item["opens"]) for item in page["items"]],
			[(waiver.title, "Missing", "form"), (self.type, "Call the Camp", None)],
		)
		self.assertEqual([line["label"] for line in card["to_do"]], ["Forms to do: 1"])
		self.assertEqual((person["ready"], len(person["items"])), (0, 2))

	def test_the_camp_weeks_of_the_staff_member_stand_there(self):
		later = self.make_staff_week("Canoe Trip", 60, health_form_needed="Not Needed")
		self.add(self.micah, later, selection="Cook")
		over = self.make_staff_week("Old Week", 80)
		self.add(self.micah, over)
		days = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -1)}
		frappe.db.set_value("Cmp Session", over.name, days)
		make_registration(self.make_staff_week("Family Camp", 90), self.micah, selection="Camper")
		weeks = self.call(self.user, get_staff_page)["weeks"]
		self.assertEqual(
			[(week["session_title"], week["position"]) for week in weeks],
			[("Junior Week", "Counselor"), ("Canoe Trip", "Cook")],
		)
		self.assertEqual(
			(weeks[0]["registration"], weeks[0]["start_date"], weeks[0]["end_date"]),
			(self.place, getdate(self.week.start_date), getdate(self.week.end_date)),
		)

	def test_a_check_for_two_camp_weeks_stands_there_once_until_it_covers_both(self):
		later = self.make_staff_week("Canoe Trip", 60, health_form_needed="Not Needed")
		self.add(self.micah, later)
		self.check(expires_on=add_days(nowdate(), 40))
		[item] = self.call(self.user, get_staff_page)["items"]
		self.assertEqual((item["state"], item["session_title"]), ("Expired", "Canoe Trip"))
		self.check(days=-1)
		self.assertEqual(self.call(self.user, get_staff_page)["items"], [])

	def test_the_health_form_of_a_later_season_is_no_reason_to_say_that_all_is_done(self):
		"""Nobody can fill it in yet, and the screen says from which day on."""
		self.check(expires_on=add_days(nowdate(), 1000))
		page = self.call(self.user, get_staff_page)
		self.assertEqual((page["items"], page["is_ready"]), ([], True))
		later = self.make_staff_week("Canoe Trip", 900, health_form_needed="Every Camper")
		self.add(self.micah, later)
		page = self.call(self.user, get_staff_page)
		first_day = get_renewal_day(later.start_date)
		self.assertEqual(
			[(item["kind"], item["opens"], item["opens_on"]) for item in page["items"]],
			[("Health Form", None, first_day)],
		)
		self.assertFalse(page["is_ready"])
		[person] = self.call(self.user, get_forms)["people"]
		waiting = [item for item in person["items"] if item["state"] != "Done"]
		self.assertEqual((waiting, person["ready"]), (page["items"], False))

	def test_nobody_reads_the_places_of_a_child_as_their_own(self):
		tim = self.make_member("Tim", 16, "Child")
		self.add(tim, self.week, confirmed=["under_age"])
		mother = self.give_login(self.mother)
		page = self.call(mother, get_staff_page)
		self.assertEqual((page["weeks"], page["items"]), ([], []))
		[week] = self.call(tim.user, get_staff_page)["weeks"]
		self.assertEqual(week["position"], "Counselor")

	def test_a_counselor_whom_the_household_calls_a_child_does_the_health_form_alone(self):
		sam = self.make_member("Sam", 20, "Child")
		week = self.make_staff_week("Canoe Trip", 60, health_form_needed="Every Camper")
		self.add(sam, week)
		[health] = [item for item in self.call(sam.user, get_staff_page)["items"] if item["kind"] != "Check"]
		self.assertEqual((health["kind"], health["opens"]), ("Health Form", "health"))
		self.assertTrue(self.call(sam.user, get_health_form, sam.name))
		mother = self.give_login(self.mother)
		self.assertRaises(frappe.PermissionError, self.call, mother, get_health_form, sam.name)
		profile = make_profile(sam.name)
		self.assertEqual(list(get_readers(profile.subjects).values()), [[sam.name]])
