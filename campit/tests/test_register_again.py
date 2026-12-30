# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Register Again: whom Home invites, which camp week stands ready, and who reads the answers of last time."""

from unittest.mock import patch

import frappe
from frappe.utils import add_years, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.seats import DECLINED
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.home import get_home
from campit.orders import place_order
from campit.register import get_register
from campit.tests.clock import at
from campit.tests.people import forget_people, make_household, make_person, make_user
from campit.tests.test_family import FamilyTestCase
from campit.tests.test_navigation import keep_payment_mode, set_payment_mode
from campit.tests.test_orders import make_key
from campit.tests.test_photos import get_picture
from campit.uploads import save_upload

LAST_SUMMER, THIS_SPRING = "2026-05-01 12:00:00", "2027-03-01 12:00:00"
QUESTIONS = [
	{"label": "Shirt size", "question_type": "Select", "options": "Small\nLarge", "is_required": 1},
	{"label": "Friends", "question_type": "Small Text"},
	{"label": "May swim", "question_type": "Check"},
	{"label": "Photo", "question_type": "Attach"},
]
ANSWERS = {"shirt_size": "Large", "friends": "Noah"}


class ReturningTestCase(SeasonTestCase, FamilyTestCase):
	"""It is spring. Ben and Lily went to Junior Week last summer, and the camp has copied it."""

	def setUp(self):
		self.enterContext(at(THIS_SPRING))
		super().setUp()
		keep_payment_mode(self)
		set_payment_mode("Free")
		self.enterContext(patch.object(frappe, "enqueue"))
		self.lily = make_person("Lily", 8, gender="Female").name
		self.add_to_household(self.home, self.lily, CHILD)
		self.form = make_form(QUESTIONS, title="Before You Come")
		self.last = self.make_week("2026-07-05", title="Junior Week 2026", question_set=self.form.name)
		self.coming = self.copy(self.last, "2027-07-04", title="Junior Week 2027")

	def add_to_household(self, household: str, person: str, role: str) -> None:
		doc = frappe.get_doc("Cmp Household", household)
		doc.append("members", {"member": person, "household_role": role})
		doc.save()

	def copy(self, week, day: str, **values):
		values = {"title": week.title, "question_set": week.question_set, "copied_from": week.name, **values}
		return self.make_week(day, week.session_type, **values)

	def go(self, person: str, week=None, user: str | None = None, answers: dict | None = None, **line) -> str:
		"""The registration that the family of *person* made last summer."""
		week = week or self.last
		line = {"attendee": person, "session": week.name, "selection": "Camper", **line}
		line["answers"] = (ANSWERS if answers is None else answers) if week.question_set else {}
		with at(LAST_SUMMER):
			order = self.call(user or self.parent, place_order, {"lines": [line]}, make_key())
		return order["registrations"][0]["name"]

	def come_back(self, person: str, week=None):
		"""A registration of *person* for the coming season."""
		week = week or self.coming
		answers = [{"question": "shirt_size", "answer": "Small"}] if week.question_set else []
		return make_registration(week, frappe.get_doc("Cmp Person", person), answers=answers)

	def make_father(self) -> str:
		"""The father of Ben in his other home."""
		father = make_user("Camp Family")
		self.dan = make_person("Dan", 40, user=father).name
		self.reed = make_household("Reed", {self.dan: ADULT, self.ben: CHILD}).name
		return father

	def get_names(self, user: str | None = None) -> list[str]:
		return [row["first_name"] for row in self.call(user or self.parent, get_home)["again"]]

	def get_again(self, user: str | None = None) -> dict[str, dict]:
		return self.call(user or self.parent, get_register, again=True)["again"]

	def get_weeks(self, person: str | None = None) -> list[tuple]:
		return [(row["session"], row["selection"]) for row in self.get_again()[person or self.ben]["weeks"]]


class TestInvited(ReturningTestCase):
	def test_home_names_the_children_who_were_here_until_they_are_back(self):
		self.go(self.ben), self.go(self.lily)
		self.assertEqual(self.get_names(), ["Ben", "Lily"])
		self.assertEqual(
			self.call(self.parent, get_home)["again"][0], {"person": self.ben, "first_name": "Ben"}
		)
		self.assertEqual(set(self.get_again()), {self.ben, self.lily})
		self.come_back(self.ben)
		self.assertEqual(self.get_names(), ["Lily"])
		self.come_back(self.lily)
		self.assertEqual((self.get_names(), self.get_again()), ([], {}))

	def test_a_cancelled_place_brings_the_name_back(self):
		self.go(self.ben)
		registration = self.come_back(self.ben)
		registration.db_set("status", "Cancelled")
		self.assertEqual(self.get_names(), ["Ben"])
		# Not beside the card that says that the camp cannot take him.
		registration.db_set("cancel_reason", DECLINED)
		self.assertEqual((self.get_names(), self.get_again()), ([], {}))

	def test_only_a_confirmed_place_of_a_camper_in_the_last_season_counts(self):
		"""Lily is the one who had it, so there was a last season."""
		self.go(self.lily)
		older = self.make_week("2025-07-06")
		self.register(frappe.get_doc("Cmp Person", self.ben), older)
		waiting = self.go(self.ben)
		for status in ("Waitlisted", "Pending", "Cancelled"):
			with self.subTest(status):
				frappe.db.set_value("Cmp Registration", waiting, "status", status)
				self.assertEqual(self.get_names(), ["Lily"])
		frappe.db.set_value("Cmp Registration", waiting, {"status": "Confirmed", "is_staff": 1})
		self.assertEqual(self.get_names(), ["Lily"])

	def test_nobody_else_is_invited(self):
		"""The one who lives there, the family next door, the office, and the father who did not register him."""
		self.go(self.ben)
		father = self.make_father()
		for user in ("Guest", self.lodger, self.neighbor, make_user("Camp Office"), father):
			with self.subTest(user):
				self.assertEqual((self.get_names(user), self.get_again(user)), ([], {}))

	def test_a_guardian_whom_a_restriction_keeps_away_is_not_invited(self):
		forget_people()
		self.go(self.ben), self.go(self.lily)
		restrict(self.ben, self.anna)
		self.assertEqual((self.get_names(), set(self.get_again())), (["Lily"], {self.lily}))

	def test_the_home_that_a_child_left_is_not_invited(self):
		self.go(self.ben)
		home = frappe.get_doc("Cmp Household", self.home)
		home.members = [row for row in home.members if row.member != self.ben]
		home.save()
		self.assertEqual((self.get_names(), self.get_again()), ([], {}))

	def test_a_child_with_a_login_asks_a_parent_until_the_eighteenth_birthday(self):
		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", own)
		self.go(self.ben)
		self.assertEqual((self.get_names(own), self.get_again(own)), ([], {}))
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertEqual((self.get_names(own), set(self.get_again(own))), (["Ben"], {self.ben}))
		# A guardian registers a pupil of 18 too.
		self.assertEqual(self.get_names(), ["Ben"])

	def test_a_camp_week_of_the_coming_season_has_to_be_open_to_them(self):
		self.go(self.ben)
		for values, names in (
			({"allow_sign_ups": 0}, []),
			({"publish": 0}, []),
			({"min_age": 14}, []),
			# Whoever is too late still goes on the waitlist.
			({"capacity": 1}, ["Ben"]),
		):
			with self.subTest(values):
				frappe.db.savepoint("campit_week")
				if values.get("capacity"):
					self.come_back(make_person("Noah", 9).name)
				self.coming.db_set(values)
				frappe.clear_document_cache("Cmp Session", self.coming.name)
				self.assertEqual(
					(self.get_names(), list(self.get_again())), (names, [self.ben] if names else [])
				)
				frappe.db.rollback(save_point="campit_week")
				self.coming.reload()

	def test_a_retreat_does_not_stand_in_for_the_summer_camp(self):
		self.go(self.ben)
		self.make_week("2027-04-09", "Retreat", days=2)
		make_registration(
			self.make_week("2027-05-14", "Retreat", days=2), frappe.get_doc("Cmp Person", self.ben)
		)
		self.assertEqual(self.get_names(), ["Ben"])
		self.coming.db_set("allow_sign_ups", 0)
		frappe.clear_document_cache("Cmp Session", self.coming.name)
		self.assertEqual(self.get_names(), [])


class TestCampWeek(ReturningTestCase):
	def test_the_copy_stands_ready(self):
		self.make_week("2027-06-20", title="Another Week")
		self.go(self.ben)
		self.assertEqual(self.get_weeks(), [(self.coming.name, "Camper")])

	def test_the_copy_of_a_copy_counts_when_nobody_came_the_year_between(self):
		skipped = self.copy(self.last, "2027-07-04")
		self.coming.db_set("copied_from", skipped.name)
		skipped.db_set({"start_date": "2025-07-06", "end_date": "2025-07-11"})
		self.make_week("2027-06-20")
		self.go(self.ben)
		self.assertEqual(self.get_weeks(), [(self.coming.name, "Camper")])

	def test_who_is_too_old_now_gets_the_first_one_of_the_same_type_that_fits(self):
		self.coming.update({"max_age": 8}).save()
		self.make_week("2027-06-20", "Day Camp Week")
		self.make_week("2027-06-27", min_age=14)
		second = self.make_week("2027-07-11", title="Teen Week")
		self.make_week("2027-07-18")
		self.go(self.ben)
		self.assertEqual(self.get_weeks(), [(second.name, "Camper")])

	def test_nothing_stands_ready_when_nothing_fits_or_the_copy_is_full(self):
		self.go(self.ben)
		self.make_week("2027-06-20", "Day Camp Week")
		self.coming.update({"max_age": 8}).save()
		self.assertEqual(self.get_weeks(), [])
		self.coming.update({"max_age": 0, "capacity": 1}).save()
		self.make_week("2027-07-11")
		self.come_back(make_person("Noah", 9).name)
		self.assertEqual(self.get_weeks(), [])

	def test_a_full_selection_of_last_time_does_not_stand_ready(self):
		selections = [{"selection": "Camper", "capacity": 1}, {"selection": "Commuter"}]
		self.coming.update({"selections": selections}).save()
		self.come_back(make_person("Noah", 9).name)
		self.go(self.ben)
		self.assertEqual(self.get_weeks(), [])

	def test_two_on_the_same_days_are_never_both_ready(self):
		"""The copy goes first, also when the other place was the earlier one."""
		gone = self.make_week("2026-06-28", title="Canoe Trip")
		self.go(self.ben, gone), self.go(self.ben)
		self.make_week("2027-07-05", title="Canoe Trip")
		self.assertEqual(self.get_weeks(), [(self.coming.name, "Camper")])
		later = self.make_week("2027-07-09", title="Hiking Week")
		self.assertEqual(self.get_weeks(), [(self.coming.name, "Camper"), (later.name, "Camper")])

	def test_two_places_are_two_copies(self):
		second = self.make_week("2026-07-12", title="Second Week")
		copy = self.copy(second, "2027-07-11")
		self.go(self.ben), self.go(self.ben, second)
		self.assertEqual(self.get_weeks(), [(self.coming.name, "Camper"), (copy.name, "Camper")])

	def test_the_selection_is_the_one_of_last_time_when_it_is_still_there(self):
		selections = [{"selection": "Morning"}, {"selection": "Afternoon"}]
		self.last.update({"selections": selections}).db_update_all()
		frappe.clear_document_cache("Cmp Session", self.last.name)
		self.go(self.ben, selection="Afternoon")
		for offered, selection in (
			(["Morning", "Afternoon"], "Afternoon"),
			(["Morning", "Whole day"], None),
			(["Whole day"], "Whole day"),
		):
			with self.subTest(offered):
				self.coming.update({"selections": [{"selection": name} for name in offered]}).save()
				self.assertEqual(self.get_weeks(), [(self.coming.name, selection)])

	def test_a_family_camp_goes_by_the_age_of_today(self):
		selections = [{"selection": "Adult"}, {"selection": "Child"}]
		values = {"session_type": "Family Camp", "title": "Family Camp", "days": 2}
		camp = self.make_week("2026-08-07", **values)
		copy = self.make_week("2027-08-06", copied_from=camp.name, **values)
		for week in (camp, copy):
			week.update({"selections": selections}).save()
		self.go(self.anna, camp, selection="Child")
		self.assertEqual(self.get_weeks(self.anna), [(copy.name, "Adult")])

	def test_the_group_of_last_time_is_named_without_its_code(self):
		with at(LAST_SUMMER):
			group = make_group(self.last, organization=make_organization("First Baptist Church").name)
		self.go(self.ben), self.go(self.lily)
		frappe.db.set_value(
			"Cmp Registration",
			{"attendee": self.ben, "event": self.last.name},
			"group_reservation",
			group.name,
		)
		register = self.call(self.parent, get_register, again=True)
		self.assertEqual(
			[register["again"][child]["came_with"] for child in (self.ben, self.lily)],
			["First Baptist Church", None],
		)
		self.assertIsNone(register["group"])
		self.assertNotIn(group.join_code, frappe.as_json(register))


class TestAnswers(ReturningTestCase):
	def get_answers(self, user: str | None = None, person: str | None = None) -> dict:
		"""The answers and the open questions, or nothing at all."""
		return self.get_again(user)[person or self.ben]["answers"].get(self.form.name, {})

	def test_the_answers_come_from_the_newest_registration_that_has_some(self):
		"""Only Register Again has them, and only for whom it invites."""
		older = self.make_week("2026-06-28", question_set=self.form.name)
		self.go(self.ben, older, answers={"shirt_size": "Small"}), self.go(self.ben)
		self.go(self.ben, self.make_week("2026-07-19"))
		self.assertEqual(self.get_answers(), {"answers": ANSWERS, "open": []})
		self.assertNotIn("Noah", frappe.as_json(self.call(self.parent, get_register)))
		self.come_back(self.ben)
		self.assertEqual(self.get_again(), {})

	def test_a_tick_and_a_file_are_never_filled_in(self):
		"""The family reads that they are open. A box that nobody ticked was no answer."""
		slip = self.call(self.parent, save_upload, get_picture(), "slip.jpg").file_url
		self.go(self.ben, answers={**ANSWERS, "may_swim": 1, "photo": slip})
		self.go(self.lily, answers={**ANSWERS, "may_swim": 0})
		self.assertEqual(self.get_answers(), {"answers": ANSWERS, "open": ["may_swim", "photo"]})
		self.assertEqual(self.get_answers(person=self.lily), {"answers": ANSWERS, "open": []})

	def test_nothing_else_of_the_registration_is_filled_in(self):
		registration = self.go(self.ben, roommate_request="Caleb")
		values = {"aid_reason": "Out of work", "discount_code": "EARLY"}
		frappe.db.set_value("Cmp Registration", registration, values)
		register = frappe.as_json(self.call(self.parent, get_register, again=True))
		for word in ("Caleb", *values.values()):
			with self.subTest(word):
				self.assertNotIn(word, register)

	def test_a_question_that_changed_stays_empty(self):
		self.go(self.ben)
		self.form.reload()
		self.form.questions[0].options = "Small\nMedium"
		self.form.questions[1].label = "Whom should we keep apart"
		self.form.save()
		self.assertEqual(self.get_answers(), {"answers": {}, "open": ["shirt_size", "friends"]})

	def test_a_question_that_is_gone_is_nowhere(self):
		self.go(self.ben)
		self.form.reload().questions = self.form.questions[:1]
		self.form.save()
		self.assertEqual(self.get_answers(), {"answers": {"shirt_size": "Large"}, "open": []})

	def test_the_office_gave_no_answers_for_a_family(self):
		registration = self.go(self.ben)
		frappe.db.set_value("Cmp Registration", registration, "source", "Office")
		self.assertEqual(self.get_answers(), {})

	def test_the_other_guardian_of_the_home_reads_them_and_the_other_home_does_not(self):
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		self.add_to_household(self.home, dan, ADULT)
		self.go(self.ben)
		self.assertEqual(self.get_answers(father)["answers"], ANSWERS)

		# He lives somewhere else now, and registers Ben there, whom he took to camp himself too.
		home = frappe.get_doc("Cmp Household", self.home)
		home.members = [row for row in home.members if row.member != dan]
		home.save()
		make_household("Reed", {dan: ADULT, self.ben: CHILD})
		self.assertEqual(self.get_again(father), {})
		self.go(self.ben, self.make_week("2026-08-02"), user=father)
		self.assertEqual(self.get_answers(father), {})
		self.assertEqual(self.get_answers()["answers"], ANSWERS)

	def test_a_child_who_moves_brings_no_answers_of_the_home_they_left(self):
		"""The registration goes along to the father, and what the mother wrote does not."""
		registration = self.go(self.ben)
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		reed = make_household("Reed", {dan: ADULT, self.ben: CHILD}).name
		with at("2026-06-20 12:00:00"):
			home = frappe.get_doc("Cmp Household", self.home)
			home.members = [row for row in home.members if row.member != self.ben]
			home.save()
		self.assertEqual(frappe.db.get_value("Cmp Registration", registration, "household"), reed)
		self.assertEqual(self.get_names(father), ["Ben"])
		self.assertEqual(self.get_answers(father), {})
		self.assertEqual(self.get_again(), {})

	def test_what_a_guardian_wrote_whom_a_restriction_keeps_away_stays_closed(self):
		forget_people()
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		self.add_to_household(self.home, dan, ADULT)
		self.go(self.ben, user=father)
		self.assertEqual(self.get_answers()["answers"], ANSWERS)
		restrict(self.ben, dan)
		self.assertEqual(self.get_answers(), {})
		self.assertEqual(self.get_again(father), {})

	def test_a_grown_child_and_the_parents_read_only_what_they_wrote_themselves(self):
		own = make_user("Camp Family")
		frappe.get_doc("Cmp Person", self.ben).update(
			{"user": own, "birth_date": add_years(nowdate(), -18)}
		).save()
		self.go(self.ben)
		self.assertEqual(self.get_answers()["answers"], ANSWERS)
		self.assertEqual(self.get_answers(own), {})

		frappe.db.set_value("Cmp Registration", {"attendee": self.ben}, "owner", own)
		self.assertEqual(self.get_answers(), {})
		self.assertEqual(self.get_answers(own)["answers"], ANSWERS)

	def test_a_confidential_form_opens_only_for_the_one_who_answered(self):
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		self.add_to_household(self.home, dan, ADULT)
		self.form.reload().update({"needed_for": "Every Camper", "is_confidential": 1}).save()
		self.go(self.ben)
		self.assertEqual(self.get_answers(father), {})
		self.assertEqual(self.get_answers()["answers"], ANSWERS)
