# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Register shows a family: their own children, the camp weeks that are open, and what fits whom."""

import json

import frappe
from frappe.utils import add_days, add_to_date, add_years, now_datetime, nowdate

from campit.cmp_camp.derived import CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.test_questions import make_form
from campit.register import get_register
from campit.tests.people import make_person, make_user
from campit.tests.test_family import FamilyTestCase

KIDS = {"session_type": "Resident Week", "min_age": 7, "max_age": 12}


class RegisterTestCase(RegistrationTestCase, FamilyTestCase):
	def get_register(self, user: str | None = None, session: str | None = None) -> dict:
		return self.call(user or self.parent, get_register, session=session)

	def get_choice(self, session, person: str | None = None, user: str | None = None) -> dict:
		return self.get_register(user)["choices"][person or self.ben][session.name]


class TestWhoRegisters(RegisterTestCase):
	def test_a_guardian_registers_their_own_children(self):
		session = make_open_session(**KIDS)
		register = self.get_register()
		self.assertEqual((register["person"], register["household"]), (self.anna, self.home))
		self.assertEqual([child["name"] for child in register["children"]], [self.ben])
		self.assertEqual(
			set(register["children"][0]), {"name", "first_name", "full_name", "grade", "age", "photo"}
		)
		self.assertTrue(register["can_add_child"])
		self.assertEqual(register["choices"][self.ben][session.name]["state"], "Open")
		self.assertNotIn(self.clara, json.dumps(register, default=str))

	def test_an_other_adult_registers_only_themselves(self):
		make_open_session()
		register = self.get_register(self.lodger)
		self.assertEqual((register["children"], register["can_add_child"]), ([], False))
		self.assertEqual([person["name"] for person in register["people"]], [self.paul])
		self.assertEqual(list(register["choices"]), [self.paul])

	def test_a_pupil_of_eighteen_registers_and_so_does_a_parent(self):
		session = make_open_session(session_type="Resident Week", min_age=14, max_age=18)
		own = make_user("Camp Family")
		values = {"birth_date": add_years(nowdate(), -18), "user": own}
		frappe.get_doc("Cmp Person", self.ben).update(values).save()
		register = self.get_register()
		self.assertEqual([child["name"] for child in register["children"]], [self.ben])
		self.assertEqual(self.get_choice(session)["state"], "Open")
		register = self.get_register(own)
		self.assertEqual([person["name"] for person in register["people"]], [self.ben])
		self.assertEqual((register["children"], register["can_add_child"]), ([], False))

	def test_a_child_who_left_the_household_is_not_there(self):
		household = frappe.get_doc("Cmp Household", self.home)
		household.members = [row for row in household.members if row.member != self.ben]
		household.save()
		register = self.get_register()
		self.assertEqual(register["children"], [])
		self.assertNotIn(self.ben, register["choices"])

	def test_a_user_whom_the_camp_does_not_know_reads_why(self):
		register = self.get_register(make_user("Camp Family"))
		self.assertEqual((register["person"], register["children"], register["people"]), (None, [], []))
		self.assertFalse(register["can_add_child"])
		self.assertIn("call the camp", register["notice"])

	def test_an_adult_without_a_household_can_add_a_child_and_a_child_with_a_login_does_nothing(self):
		make_open_session()
		adult, teen = make_user("Camp Family"), make_user("Camp Family")
		micah = make_person("Micah", 30, user=adult).name
		make_person("Noah", 15, user=teen)
		register = self.get_register(adult)
		self.assertTrue(register["can_add_child"])
		self.assertEqual([person["name"] for person in register["people"]], [micah])
		register = self.get_register(teen)
		self.assertEqual((register["can_add_child"], register["people"]), (False, []))
		self.assertEqual(register["choices"], {})


class TestCampWeeks(RegisterTestCase):
	def test_only_the_weeks_that_are_open_are_there(self):
		tomorrow, yesterday = add_to_date(now_datetime(), days=1), add_to_date(now_datetime(), days=-1)
		closed = {
			"is not published": {"publish": 0},
			"takes no sign-ups": {"allow_sign_ups": 0},
			"opens tomorrow": {"sign_ups_open_on": tomorrow},
			"closed yesterday": {"sign_ups_close_on": yesterday},
			"is for staff": {"selections": [{"selection": "Counselor", "is_staff": 1}]},
		}
		closed = {reason: make_open_session(**values).name for reason, values in closed.items()}
		over = closed["is over"] = make_open_session().name
		dates = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)}
		frappe.db.set_value("Cmp Session", over, dates)
		opened = make_open_session().name
		names = [session["name"] for session in self.get_register()["sessions"]]
		self.assertIn(opened, names)
		for reason, name in closed.items():
			with self.subTest(reason):
				self.assertNotIn(name, names)

	def test_the_week_that_a_link_names_can_be_closed(self):
		later = make_open_session(
			title="Teen Week", sign_ups_open_on="2099-02-01 08:00:00", end_date="2099-07-01"
		)
		over = make_open_session(title="Fall Retreat", sign_ups_close_on=add_to_date(now_datetime(), days=-1))
		draft = make_open_session(title="Secret Week", publish=0)
		self.assertIsNone(self.get_register(session=make_open_session().name)["notice"])
		notice = self.get_register(session=later.name)["notice"]
		self.assertRegex(notice, "Teen Week opens on .*2099 at 0?8:00")
		self.assertIn("Fall Retreat is closed", self.get_register(session=over.name)["notice"])
		# A week that is not published has no name yet, like one that does not exist.
		notices = {self.get_register(session=name)["notice"] for name in (draft.name, "CSES-NONE")}
		self.assertEqual(notices, {"This camp week is not open for registration."})

	def test_a_week_brings_its_questions_and_extras(self):
		form = make_form([{"label": "Shirt size", "question_type": "Data"}])
		item = {"item": "Before care", "is_limited": 1, "quantity_needed": 2}
		session = make_open_session(question_set=form.name, items=[item])
		make_registration(session, make_person("Lily", 9), items=[{"item": "Before care", "my_quantity": 1}])
		shown = next(row for row in self.get_register()["sessions"] if row["name"] == session.name)
		self.assertEqual(shown["question_set"]["questions"][0]["label"], "Shirt size")
		self.assertEqual([(row["item"], row["left"]) for row in shown["items"]], [("Before care", 1)])
		self.assertEqual([row["selection"] for row in shown["selections"]], ["Camper"])


class TestChoices(RegisterTestCase):
	def fill(self, session, count: int, gender: str = "Male", **values):
		for _number in range(count):
			make_registration(session, make_person("Camper", 9, gender=gender), **values)

	def test_few_left_and_waitlist(self):
		session = make_open_session(**KIDS, capacity=7)
		self.assertEqual(self.get_choice(session)["state"], "Open")
		self.fill(session, 2)
		self.assertEqual(self.get_choice(session)["state"], "Few left")
		self.fill(session, 5)
		choice = self.get_choice(session)
		self.assertEqual((choice["state"], choice["full_selections"]), ("Waitlist", ["Camper"]))

	def test_a_boy_waits_for_a_place_for_boys(self):
		session = make_open_session(**KIDS, male_capacity=1)
		self.fill(session, 1)
		lily = make_person("Lily", 9, gender="Female").name
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": lily, "household_role": CHILD})
		household.save()
		self.assertEqual(self.get_choice(session)["state"], "Waitlist")
		self.assertEqual(self.get_choice(session, lily)["state"], "Open")

	def test_one_full_selection_leaves_the_others_open(self):
		selections = [{"selection": "Camper", "capacity": 1}, {"selection": "Commuter"}]
		session = make_open_session(**KIDS, selections=selections)
		self.fill(session, 1, selection="Camper")
		choice = self.get_choice(session)
		self.assertEqual((choice["state"], choice["full_selections"]), ("Open", ["Camper"]))
		self.assertEqual(choice["selections"], ["Camper", "Commuter"])

	def test_a_registered_child_and_one_who_does_not_fit(self):
		session = make_open_session(**KIDS)
		dates = {"start_date": add_days(nowdate(), 60), "end_date": add_days(nowdate(), 65)}
		teens = make_open_session(session_type="Resident Week", min_age=13, **dates)
		make_registration(session, frappe.get_doc("Cmp Person", self.ben))
		self.assertEqual(self.get_choice(session)["state"], "Registered")
		choice = self.get_choice(teens)
		self.assertEqual((choice["state"], choice["selections"]), ("Not eligible", []))
		self.assertIn("13 and older", choice["reason"])

	def test_a_child_who_waits_is_not_shown_as_registered_and_the_other_week_of_those_days_says_why(self):
		full = make_open_session(**KIDS, capacity=1)
		self.fill(full, 1)
		approval = make_open_session(**KIDS, sign_up_requires_approval=1, **self.dates_in(90))
		for session in (full, approval):
			make_registration(session, frappe.get_doc("Cmp Person", self.ben))
		same_days = make_open_session(**KIDS)

		self.assertEqual(self.get_choice(full)["status"], "Waitlisted")
		self.assertEqual(self.get_choice(approval)["status"], "Pending")
		choice = self.get_choice(same_days)
		self.assertEqual((choice["state"], choice["is_clash"]), ("Not eligible", True))
		self.assertIn("another camp week on these days", choice["reason"])
		too_young = make_open_session(session_type="Resident Week", min_age=13)
		self.assertNotIn("is_clash", self.get_choice(too_young))

	def dates_in(self, days: int) -> dict:
		return {"start_date": add_days(nowdate(), days), "end_date": add_days(nowdate(), days + 5)}

	def test_a_family_camp_starts_with_adult_or_child_by_age(self):
		selections = [{"selection": name} for name in ("Adult", "Child", "Infant")]
		camp = make_open_session(session_type="Family Camp", selections=selections)
		register = self.get_register()
		self.assertEqual(register["choices"][self.ben][camp.name]["preselect"], "Child")
		self.assertEqual(register["choices"][self.anna][camp.name]["preselect"], "Adult")
		self.assertNotIn("preselect", self.get_choice(make_open_session(**KIDS)))

	def test_who_waits_for_the_camp(self):
		self.assertFalse(self.get_choice(make_open_session(**KIDS))["needs_approval"])
		self.assertTrue(
			self.get_choice(make_open_session(**KIDS, sign_up_requires_approval=1))["needs_approval"]
		)
		frappe.db.set_value("Cmp Person", self.ben, "gender", "Unverified")
		self.assertTrue(self.get_choice(make_open_session(**KIDS, male_capacity=9))["needs_approval"])

	def test_nobody_makes_themselves_a_counselor(self):
		staff = {"selection": "Counselor", "is_staff": 1}
		week = make_open_session(**KIDS, selections=[{"selection": "Camper"}, staff])
		retreat = make_open_session(selections=[{"selection": "Camper"}, staff])
		register = self.get_register()
		self.assertNotIn("Counselor", json.dumps(register, default=str))
		self.assertEqual(register["choices"][self.anna][week.name]["state"], "Not eligible")
		self.assertEqual(register["choices"][self.anna][retreat.name]["selections"], ["Camper"])
