# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Arriving: whom the gate finds, what the card says and never says, who comes in and what stops them."""

from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, format_date, get_datetime, getdate, now_datetime, nowdate

from campit.arrive import check_in, confirm_place, find_arrivals, get_not_here_yet, undo
from campit.cmp_camp import readiness
from campit.cmp_camp.day_codes import SIGNS, find_households
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.required_forms import add_response
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import make_check
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.cmp_staff.test_duty import NOT_OPEN, DutyTestCase
from campit.home import get_pass
from campit.tests.clock import at
from campit.tests.people import make_household, make_person
from campit.tests.reads import answer
from campit.tests.test_orders import make_key

NOT_FOUND = "We can't find this camper."
ONLY_A_MANAGER = "Only a Camp Manager can do this. Call the director."
OFFICE_FIRST = "The office has to confirm this place first."
MISSING = "Something is missing that the camp needs first."


class GateTestCase(DutyTestCase):
	"""Lea and Dan with Ben and Mia, who come to Junior Week, which has nights. It is noon on its third day."""

	def setUp(self):
		# A test here counts and searches, so nothing of the one before it may be left.
		frappe.db.savepoint("campit_gate")
		self.addCleanup(frappe.db.rollback, save_point="campit_gate")
		super().setUp()
		self.enterContext(at(f"{nowdate()} 12:00"))
		self.week.db_set("health_form_needed", "Not Needed")
		frappe.clear_document_cache("Cmp Session", self.week.name)
		self.lea = make_person("Lea", 38, primary_phone="+1 555 234 0101")
		self.dan = make_person("Dan", 40, primary_phone="+1 555 234 0199")
		self.ben, self.mia = make_person("Ben", 9), make_person("Mia", 7)
		roles = {self.lea.name: ADULT, self.dan.name: ADULT, self.ben.name: CHILD, self.mia.name: CHILD}
		self.home = make_household("Hillcrest", roles, primary_contact=self.lea.name).name
		self.bens, self.mias = self.register(self.ben), self.register(self.mia)

	def register(self, person: Document, week: Document | None = None, **values) -> Document:
		values = {"household": person.reload().family, "override_reason": "The director said yes", **values}
		return make_registration(week or self.week, person, **values)

	def make_day_camp(self, first: int = -2, last: int = 4, **values) -> Document:
		values = {"session_type": "Day Camp Week", "start_time": "09:00:00", "end_time": "16:00:00", **values}
		return self.make_running_week("Day Camp", first, last, health_form_needed="Not Needed", **values)

	def find(self, search: str | None = None, user: str = GATE, **values) -> list[dict]:
		return self.call(self.users[user], find_arrivals, search, **values)["cards"]

	def get_card(self, search: str | None = None, user: str = GATE, **values) -> dict:
		[card] = self.find(search, user, **values)
		return card

	def get_person(self, registration: Document, user: str = GATE) -> dict:
		"""What the card of the household says about the camper of *registration*."""
		for card in self.find(registration.attendee_name, user):
			for person in card["people"]:
				if person["registration"] == registration.name:
					return person
		self.fail(f"{registration.attendee_name} is on no card")

	def arrive(self, *registrations: Document, user: str = GATE, key: str | None = None, **values) -> dict:
		names = [registration.name for registration in registrations]
		return self.call(self.users[user], check_in, names, key or make_key(), **values)

	def get_names(self, result: dict, key: str = "arrived") -> list[str]:
		return [row["registration"] for row in result[key]]

	def get_stays(self, person: Document) -> list[tuple]:
		filters = {"person": person.name}
		fields = ["registration", "status"]
		return list(frappe.get_all(CHECK_IN, filters, fields, order_by="arrived_on, creation", as_list=True))

	def assert_stopped(
		self, why: str, *registrations: Document, can_override: bool = False, **values
	) -> None:
		result = self.arrive(*registrations, **values)
		self.assertEqual(result["arrived"], [])
		found = [(row["registration"], row["why"], row["can_override"]) for row in result["stopped"]]
		self.assertCountEqual(found, [(row.name, why, can_override) for row in registrations])


class TestSearch(GateTestCase):
	def test_each_way_to_find_a_household(self):
		for text in (
			"Ben Testfamily",
			"testfam ben",
			"Ben",
			"MI",
			"Lea Testf",
			"dán",
			"0199",
			"234-01",
			"(555) 234 0101",
		):
			with self.subTest(text):
				cards = [card for card in self.find(text) if card["title"] == "Hillcrest"]
				self.assertEqual(len(cards), 1)
				people = [person["name"] for person in cards[0]["people"]]
				self.assertEqual(people, ["Ben Testfamily", "Mia Testfamily"])
		for text in ("Zebulon", "B", "019", "12", "Ben 12", "9999999", "'; drop", "%", "Hillcrest"):
			with self.subTest(text):
				self.assertNotIn("Hillcrest", [card["title"] for card in self.find(text)])

	def test_the_beginning_of_a_name_comes_first(self):
		for first, last in (("Ruben", "Oak"), ("Bennet", "Pine"), ("Ada", "Van den Benthem")):
			person = make_person(first, 9, last_name=last)
			make_household(last, {person.name: CHILD})
			self.register(person)
		titles = [card["title"] for card in self.find("ben")]
		self.assertLess(titles.index("Pine"), titles.index("Oak"))
		self.assertLess(titles.index("Hillcrest"), titles.index("Oak"))
		self.assertIn("Van den Benthem", titles)

	def test_at_most_twenty_cards(self):
		for number in range(21):
			self.register(make_person(f"Quentin{number}", 9))
		result = self.call(self.users[GATE], find_arrivals, "Quentin")
		self.assertEqual((len(result["cards"]), result["has_more"]), (20, True))
		self.assertFalse(self.call(self.users[GATE], find_arrivals, "Quentin1")["has_more"])

	def test_only_the_camp_weeks_of_today(self):
		"""One that is over stays with the gate while somebody is still here, and nobody arrives there any more."""
		over = self.make_running_week("Senior Week", -9, -3)
		later = self.make_running_week("Canoe Trip", 3, 6)
		joash, jotham = make_person("Joash", 12), make_person("Jotham", 12)
		first, second = self.register(joash, over), self.register(jotham, later)
		with at(f"{self.day(-4)} 12:00"):
			self.arrive(first)
		self.assertEqual(self.find("Joash") + self.find("Jotham"), [])
		for registration in (first, second):
			self.assert_refused(self.users[GATE], NOT_FOUND, check_in, [registration.name], make_key())

	def test_the_pass_opens_the_card_and_proves_nothing(self):
		card = self.get_card(pass_key=self.bens.pass_key)
		self.assertEqual((card["kind"], card["title"], len(card["people"])), ("household", "Hillcrest", 2))
		later = self.register(make_person("Jotham", 12), self.make_running_week("Canoe Trip", 3, 6))
		cook = self.get_card(pass_key=self.place.pass_key)
		self.assertEqual([person["name"] for person in cook["people"]], ["Micah Testfamily"])
		for key in ("https://example.com", "x" * 20, later.pass_key, " "):
			with self.subTest(key), self.assertRaises(frappe.DoesNotExistError) as refusal:
				self.find(pass_key=key)
			self.assertEqual(str(refusal.exception), "We can't find this pass. Please search by name.")
		restrict(self.ben.name, self.people[GATE].name)
		with self.assertRaises(frappe.DoesNotExistError):
			self.find(pass_key=self.bens.pass_key)

	def test_a_group_that_travels_together_is_one_card(self):
		leader = make_person("Timothy", 45)
		church = make_organization("Hill Chapel")
		values = {"leader": leader.name, "travels_together": 1, "status": "Closed"}
		group = make_group(self.week, organization=church.name, **values)
		other = make_group(self.week, organization=make_organization("Hill Mission").name, status="Closed")
		names = ("Ada", "Omar", "Pia")
		for name in names:
			self.register(make_person(name, 9), group_reservation=group.name)
		self.bens.db_set("group_reservation", other.name)
		cards = {card["title"]: card for card in self.find("hill")}
		self.assertEqual(cards["Hill Chapel"]["kind"], "group")
		self.assertEqual(
			[person["name"] for person in cards["Hill Chapel"]["people"]],
			[f"{name} Testfamily" for name in names],
		)
		# The others come with their families.
		self.assertNotIn("Hill Mission", cards)
		self.assertEqual(cards["Hillcrest"]["kind"], "household")
		self.assertEqual(self.get_card("Pia")["kind"], "household")

	def test_without_a_search_the_staff_stand_there(self):
		result = self.call(self.users[GATE], find_arrivals)
		cards = {card["key"]: card for card in result["cards"]}
		card = cards[f"staff:{self.week.name}"]
		self.assertEqual((card["kind"], card["title"]), ("staff", "Staff of Junior Week"))
		self.assertEqual(
			[(person["name"], person["position"]) for person in card["people"]],
			[("Micah Testfamily", "Counselor")],
		)
		[week] = [week for week in result["weeks"] if week["name"] == self.week.name]
		self.assertEqual(
			week,
			{
				"name": self.week.name,
				"title": "Junior Week",
				"starts_on": None,
				"to_come": 2,
				"to_confirm": 0,
			},
		)
		self.arrive(self.bens)
		result = self.call(self.users[GATE], find_arrivals)
		[week] = [week for week in result["weeks"] if week["name"] == self.week.name]
		self.assertEqual(week["to_come"], 1)
		self.mias.db_set("status", "Pending")
		[week] = self.call(self.users[GATE], find_arrivals)["weeks"]
		self.assertEqual((week["to_come"], week["to_confirm"]), (0, 1))


class TestCard(GateTestCase):
	def test_what_it_says(self):
		self.bens.db_set("cabin", make_cabin(room_name="Oak").name)
		person = self.get_person(self.bens)
		self.assertEqual(
			person,
			{
				"registration": self.bens.name,
				"name": "Ben Testfamily",
				"first_name": "Ben",
				"photo": None,
				"session": self.week.name,
				"session_title": "Junior Week",
				"cabin": "Oak",
				"position": None,
				"here": None,
				"stays_from": None,
				"why": None,
				"can_override": False,
				"can_confirm": False,
				"missing": [],
				"nurse": None,
			},
		)
		self.ben.reload().update({"photo": "/private/files/ben.png"}).save()
		photo = self.get_person(self.bens)["photo"]
		self.assertIn(f"campit.staff_app.get_camper_photo?person={self.ben.name}", photo)

	def test_what_is_missing_without_the_name_of_a_confidential_form(self):
		make_waiver(title="Rope Course", blocks_check_in=1)
		person = self.get_person(self.bens)
		self.assertEqual((person["missing"], person["why"]), (["Rope Course"], MISSING))
		make_waiver(title="Zebrafish Report", is_confidential=1)
		make_waiver(title="Quagga Report", is_confidential=1)
		for user in (GATE, DIRECTOR):
			person = self.get_person(self.bens, user)
			self.assertEqual(person["missing"], ["Rope Course", "One more form. Ask the office."])
			self.assertEqual(person["can_override"], user == DIRECTOR)
			text = answer(lambda user=user: self.call(self.users[user], find_arrivals, "Ben"))
			for word in ("Zebrafish", "Quagga"):
				self.assertNotIn(word, text)

	def test_the_gate_reads_nothing_of_an_item_that_it_must_not_know(self):
		def ask_for_money(row, facts):
			values = {"key": "zebrafish", "label": "Zebrafish Deposit", "state": "Missing", "opens": None}
			return [readiness.make_item(row, "Zebrafish", blocks_check_in=True, **values)]

		with patch.object(readiness, "KINDS", (*readiness.KINDS, ask_for_money)):
			[item] = readiness.get_items(self.bens.name)
			self.assertEqual(item["label"], "Zebrafish Deposit")
			for user in (GATE, DIRECTOR):
				person = self.get_person(self.bens, user)
				self.assertEqual((person["missing"], person["why"]), ([], None))

	def test_the_nurse_gets_a_number_and_the_gate_no_medicine(self):
		make_medication(self.ben.name, medication_name="Zebrafishazole", instructions="Quaggaverdict")
		person = self.get_person(self.bens)
		self.assertEqual(person["nurse"], "Please go to the nurse with 1 medicine")
		make_medication(self.ben.name, medication_name="Zebrafishine")
		self.assertEqual(self.get_person(self.bens)["nurse"], "Please go to the nurse with 2 medicines")
		profile = make_profile(self.mia.name, chronic_conditions="Zebrafishallergy")
		self.assertIsNone(self.get_person(self.mias)["nurse"])
		profile.db_set("review_status", "Needs Follow-Up")
		self.assertEqual(self.get_person(self.mias)["nurse"], "Please go to the nurse")
		self.assertIsNone(self.get_person(self.bens)["why"])
		for user in (GATE, DIRECTOR):
			text = answer(lambda user=user: self.call(self.users[user], find_arrivals, "Ben"))
			self.assertNotRegex(text, "(?i)zebrafish|quagga")

		self.set_switch("enable_health_center", 0)
		self.assertEqual(
			self.get_person(self.bens)["nurse"], "2 medicines. Please ask the parent who keeps them."
		)
		self.assertIsNone(self.get_person(self.mias)["nurse"])

	def test_a_staff_check_is_never_named(self):
		self.checks[COUNSELOR].db_set("status", "Not Cleared")
		card = next(card for card in self.find("Micah") if card["kind"] == "staff")
		[person] = card["people"]
		self.assertEqual((person["why"], person["missing"]), ("The office has to look at this first.", []))
		self.assertNotIn(self.check_type, frappe.as_json(card))

	def test_a_restriction_shows_to_nobody(self):
		"""Arriving needs no list of adults. The volunteer whom it means does not see the child."""
		restrict(self.ben.name, self.people[GATE].name, description="Zebrafish", reason="Quaggaverdict")
		[card] = [card for card in self.find("Mia") if card["title"] == "Hillcrest"]
		self.assertEqual([person["name"] for person in card["people"]], ["Mia Testfamily"])
		self.assertEqual(self.find("Ben"), [])
		for user in (GATE, DIRECTOR):
			text = answer(lambda user=user: self.call(self.users[user], find_arrivals, "Mia"))
			self.assertNotRegex(text, "(?i)zebrafish|quagga|restrict")
		self.assertNotIn(
			self.bens.name, frappe.as_json(self.call(self.users[GATE], get_not_here_yet, self.week.name))
		)
		refusal = "We can't find this camper."
		names = [self.mias.name, self.bens.name]
		self.assert_refused(self.users[GATE], refusal, check_in, names, make_key())
		self.assertEqual(self.get_stays(self.mia), [])
		self.assertEqual(self.get_names(self.arrive(self.bens, user=DIRECTOR)), [self.bens.name])

	def test_each_status(self):
		pending = "The office has to confirm this place first."
		for status, why in (
			("Pending", pending),
			("Waitlisted", "On the waitlist. The camp week has no place yet."),
			("Cancelled", "This registration is cancelled."),
		):
			self.bens.db_set("status", status)
			for user in (GATE, DIRECTOR):
				with self.subTest(status, user=user):
					person = self.get_person(self.bens, user)
					self.assertEqual((person["why"], person["can_override"]), (why, False))
					self.assertEqual(person["can_confirm"], user == DIRECTOR and status == "Pending")
					self.assert_stopped(why, self.bens, user=user)
			# No reason of a Camp Manager gives someone a place.
			self.assert_stopped(why, self.bens, user=DIRECTOR, override_reason="They are here")

	def test_a_place_that_waits_for_a_payment_says_so_to_a_camp_manager_alone(self):
		self.bens.db_set({"status": "Pending", "hold_expires_on": f"{self.day(1)} 12:00:00"})
		self.assertEqual(self.get_person(self.bens)["why"], OFFICE_FIRST)
		person = self.get_person(self.bens, DIRECTOR)
		self.assertEqual((person["why"], person["can_confirm"]), ("This place waits for the payment.", False))

	def test_a_cancelled_registration_hides_behind_a_new_one(self):
		self.bens.db_set("status", "Cancelled")
		again = self.register(self.ben)
		card = self.get_card("Ben")
		self.assertCountEqual(
			[person["registration"] for person in card["people"]], [again.name, self.mias.name]
		)


class TestCheckIn(GateTestCase):
	def test_check_in_all_takes_whom_nothing_stops_and_names_the_others(self):
		waiver = make_waiver(blocks_check_in=1)
		add_response(waiver, self.mias)
		result = self.arrive(self.bens, self.mias)
		[row] = result["arrived"]
		[check_in_] = frappe.get_all(CHECK_IN, {"person": self.mia.name}, ["name", "checked_in_by"])
		self.assertEqual(
			row,
			{
				"registration": self.mias.name,
				"check_in": check_in_.name,
				"name": "Mia Testfamily",
				"code": None,
			},
		)
		self.assertEqual(check_in_.checked_in_by, self.users[GATE])
		self.assertEqual(
			result["stopped"],
			[
				{
					"registration": self.bens.name,
					"name": "Ben Testfamily",
					"why": MISSING,
					"can_override": False,
				}
			],
		)

	def test_a_camp_manager_goes_on_with_a_reason(self):
		make_waiver(blocks_check_in=1)
		self.assert_stopped(MISSING, self.bens, user=DIRECTOR, can_override=True)
		self.assert_stopped(MISSING, self.bens, user=DIRECTOR, can_override=True, override_reason="  ")
		names = [self.bens.name]
		key = make_key()
		self.assert_refused(self.users[GATE], ONLY_A_MANAGER, check_in, names, key, "They promised")
		fresh = self.register(make_person("Fay", 30))
		result = self.arrive(self.bens, self.mias, user=DIRECTOR, override_reason="They promised")
		self.assertCountEqual(self.get_names(result), [self.bens.name, self.mias.name])
		row = frappe.get_doc(CHECK_IN, {"registration": self.bens.name})
		self.assertEqual(
			(row.arrival_overridden_by, row.arrival_override_reason), (self.users[DIRECTOR], "They promised")
		)
		self.assertEqual(self.get_person(self.bens)["missing"], ["Test Waiver"])
		# Whom nothing stopped keeps no reason.
		frappe.db.set_value("Cmp Question Set", {"title": "Test Waiver"}, "is_active", 0)
		frappe.clear_cache()
		self.arrive(fresh, user=DIRECTOR, override_reason="They promised")
		row = frappe.get_doc(CHECK_IN, {"registration": fresh.name})
		self.assertFalse(row.arrival_overridden_by or row.arrival_override_reason)

	def test_a_second_tap_changes_nothing(self):
		key = make_key()
		first = self.arrive(self.bens, self.mias, key=key)
		self.assertEqual(self.arrive(self.bens, self.mias, key=key), first)
		self.assertEqual(self.get_stays(self.ben), [(self.bens.name, ON_SITE)])
		since = "12:00 PM"
		why = f"Here already, since {since}."
		result = self.arrive(self.bens)
		self.assertEqual(result["stopped"][0]["why"].replace("\u202f", " "), why)
		# Somebody undid it before the second tap came.
		self.call(self.users[GATE], undo, first["arrived"][0]["check_in"], "Not Ben")
		result = self.arrive(self.bens, self.mias, key=key)
		self.assertEqual(self.get_names(result), [self.mias.name])
		self.assertEqual(result["stopped"][0]["why"], "This changed in the meantime. Please search again.")
		self.assertRaises(frappe.ValidationError, self.arrive, self.bens, key="short")

	def test_who_comes_a_day_early(self):
		week = self.make_running_week("Canoe Trip", 1, 6, health_form_needed="Not Needed")
		camper, cook = (
			self.register(make_person("Jotham", 12), week),
			self.register(make_person("Titus", 40), week, selection="Counselor"),
		)
		self.make_cleared(cook)
		why = f"This camp week starts on {format_date(week.start_date, 'medium')}."
		self.assert_stopped(why, camper)
		self.assertEqual(self.get_names(self.arrive(cook)), [cook.name])
		result = self.arrive(camper, user=DIRECTOR, override_reason="A long drive")
		self.assertEqual(self.get_names(result), [camper.name])
		weeks = self.call(self.users[GATE], find_arrivals)["weeks"]
		[found] = [found for found in weeks if found["name"] == week.name]
		self.assertEqual((found["starts_on"], found["to_come"]), (getdate(week.start_date), 0))

	def test_the_staff_need_their_forms_too(self):
		self.week.db_set("health_form_needed", "Every Camper")
		frappe.clear_document_cache("Cmp Session", self.week.name)
		self.assertEqual(self.get_person(self.place)["missing"], ["Health form"])
		self.assert_stopped(MISSING, self.place)
		self.assert_stopped(MISSING, self.place, user=DIRECTOR, can_override=True)

	def make_cleared(self, registration: Document) -> None:
		make_check(registration.attendee, self.check_type, days=-30)

	def test_a_counselor_who_is_not_cleared(self):
		self.checks[COUNSELOR].db_set("expires_on", self.day(1))
		why = "The office has to look at this first."
		self.assert_stopped(why, self.place)
		self.assertEqual(self.get_person(self.place)["missing"], [], "The gate reads nothing of a check")
		self.assert_stopped(why, self.place, user=DIRECTOR, can_override=True)
		result = self.arrive(self.place, user=DIRECTOR, override_reason="The new card comes today")
		self.assertEqual(self.get_names(result), [self.place.name])

	def test_a_child_of_two_camp_weeks_in_a_row(self):
		ending = self.make_running_week("Senior Week", -6, 0, health_form_needed="Not Needed")
		following = self.make_running_week("Canoe Trip", 0, 6, health_form_needed="Not Needed")
		joash = make_person("Joash", 12)
		first, second = self.register(joash, ending), self.register(joash, following)
		with at(f"{self.day(-6)} 14:00"):
			self.arrive(first)
		person = self.get_person(second)
		self.assertEqual((person["here"], person["why"], person["stays_from"]), (None, None, "Senior Week"))
		waiting = self.call(self.users[GATE], get_not_here_yet, following.name)
		self.assertEqual([row["name"] for row in waiting], ["Joash Testfamily"])
		self.arrive(second)
		self.assertEqual(self.get_stays(joash), [(first.name, RELEASED), (second.name, ON_SITE)])
		# The older camp week shows where the child is now.
		words = self.get_person(first)["why"].replace("\u202f", " ")
		self.assertEqual(words, "Here already with Canoe Trip, since 12:00 PM.")
		weeks = [self.get_person(row)["here"]["other_week"] for row in (first, second)]
		self.assertEqual(weeks, ["Canoe Trip", None])

	def test_a_cook_in_two_camp_weeks(self):
		other = self.make_running_week("Family Camp", 0, 6, health_form_needed="Not Needed")
		second = self.register(self.people[COUNSELOR], other, selection="Counselor")
		self.checks[COUNSELOR].db_set("expires_on", self.day(30))
		result = self.arrive(self.place, second)
		self.assertEqual(self.get_names(result), [self.place.name])
		self.assertIn("Here already with Junior Week", result["stopped"][0]["why"])
		self.assertEqual(len(self.get_stays(self.people[COUNSELOR])), 1)
		# The first camp week goes home on day 4, and the cook stays for the other one.
		with at(f"{self.day(4)} 10:00"):
			self.assertEqual(self.get_names(self.arrive(second)), [second.name])
		self.assertEqual(
			self.get_stays(self.people[COUNSELOR]), [(self.place.name, RELEASED), (second.name, ON_SITE)]
		)

	def test_undo_needs_a_reason_and_a_second_tap_does_not_undo_more(self):
		[row] = self.arrive(self.bens)["arrived"]
		name, gate = row["check_in"], self.users[GATE]
		self.assertRaises(frappe.ValidationError, self.call, gate, undo, name, " ")
		self.assertTrue(self.get_person(self.bens)["here"]["can_undo"])
		stay = frappe.get_doc(CHECK_IN, name)
		stay.save_by_code(status=RELEASED, collected_at=now_datetime(), released_by=gate)
		self.call(gate, undo, name, "Wrong car", RELEASED)
		self.call(gate, undo, name, "Wrong car", RELEASED)
		self.assertEqual(self.get_stays(self.ben), [(self.bens.name, ON_SITE)])
		self.call(gate, undo, name, "Not Ben", ON_SITE)
		self.call(gate, undo, name, "Not Ben", ON_SITE)
		self.assertEqual(self.get_stays(self.ben), [(self.bens.name, UNDONE)])
		self.assertIsNone(self.get_person(self.bens)["here"])
		self.assert_refused(gate, NOT_FOUND, undo, "CCIN-999999", "Why")

	def test_who_must_not_collect_a_child_undoes_nothing_about_them(self):
		[row] = self.arrive(self.bens)["arrived"]
		self.assertTrue(self.get_person(self.bens, DIRECTOR)["here"]["can_undo"])
		restrict(self.ben.name, self.people[DIRECTOR].name)
		self.assertFalse(self.get_person(self.bens, DIRECTOR)["here"]["can_undo"])
		for status in (ON_SITE, RELEASED):
			if status == RELEASED:
				frappe.get_doc(CHECK_IN, row["check_in"]).save_by_code(
					status=RELEASED, collected_at=now_datetime(), released_by=self.users[DIRECTOR]
				)
			with self.subTest(status), self.assertRaisesRegex(frappe.ValidationError, "Another Camp Manager"):
				self.call(self.users[DIRECTOR], undo, row["check_in"], "Not Ben", status)
			self.assertEqual(self.get_stays(self.ben), [(self.bens.name, status)])

	def test_a_release_of_someone_whose_place_was_cancelled_is_not_undone(self):
		[row] = self.arrive(self.bens)["arrived"]
		stay = frappe.get_doc(CHECK_IN, row["check_in"])
		stay.save_by_code(status=RELEASED, collected_at=now_datetime(), released_by=self.users[GATE])
		self.bens.db_set("status", "Cancelled")
		with self.assertRaisesRegex(frappe.ValidationError, "confirm this registration again"):
			self.call(self.users[DIRECTOR], undo, stay.name, "She came back", RELEASED)
		self.assertEqual(self.get_stays(self.ben), [(self.bens.name, RELEASED)])
		self.bens.db_set("status", "Confirmed")
		self.call(self.users[DIRECTOR], undo, stay.name, "She came back", RELEASED)
		self.assertEqual(self.get_stays(self.ben), [(self.bens.name, ON_SITE)])

	def test_confirm_place(self):
		self.bens.db_set("status", "Pending")
		self.assert_refused(self.users[GATE], ONLY_A_MANAGER, confirm_place, self.bens.name)
		self.call(self.users[DIRECTOR], confirm_place, self.bens.name)
		self.assertEqual(self.bens.reload().status, "Confirmed")
		# The answer of the first tap got lost on its way to the phone.
		before = self.bens.modified
		self.call(self.users[DIRECTOR], confirm_place, self.bens.name)
		self.assertEqual(self.bens.reload().modified, before)
		self.assertEqual(self.get_names(self.arrive(self.bens)), [self.bens.name])


class TestDayCamp(GateTestCase):
	def setUp(self):
		super().setUp()
		self.set_switch("security_codes", 1)
		self.camp = self.make_day_camp()
		for registration in (self.bens, self.mias):
			registration.db_set("status", "Cancelled")
		self.bens, self.mias = self.register(self.ben, self.camp), self.register(self.mia, self.camp)

	def test_a_code_for_the_household_and_the_day(self):
		codes = {self.arrive(row)["arrived"][0]["code"] for row in (self.bens, self.mias)}
		[code] = codes
		self.assertRegex(code, f"^[{SIGNS}]{{4}}$")
		self.assertEqual(self.get_card("Ben")["code"], code)
		self.assertEqual(find_households(f" {code.lower()} "), [self.home])
		with at(f"{self.day(1)} 08:50"):
			self.assertEqual(find_households(code), [])
			[row] = self.arrive(self.bens)["arrived"]
			# One in half a million is the same by chance.
			self.assertNotEqual(row["code"], code)

	def test_the_code_stays_when_the_first_arrival_was_undone(self):
		[row] = self.arrive(self.bens)["arrived"]
		self.call(self.users[GATE], undo, row["check_in"], "Not Ben")
		self.assertEqual(self.arrive(self.mias)["arrived"][0]["code"], row["code"])

	def test_who_gets_no_code(self):
		grown = self.register(self.dan, self.camp)
		cook = self.register(self.people[COUNSELOR], self.camp, selection="Counselor")
		nights = self.register(make_person("Fay", 9))
		for registration in (grown, cook, nights):
			self.assertIsNone(self.arrive(registration)["arrived"][0]["code"], registration.title)
		self.set_switch("security_codes", 0)
		self.assertIsNone(self.arrive(self.bens)["arrived"][0]["code"])

	def test_the_same_child_on_five_days(self):
		"""Nobody recorded the release on the second day."""
		for days in range(5):
			with at(f"{self.day(days)} 08:55"):
				self.assertIsNone(self.get_person(self.bens)["here"])
				[row] = self.arrive(self.bens)["arrived"]
			if days != 1:
				frappe.get_doc(CHECK_IN, row["check_in"]).save_by_code(
					status=RELEASED, collected_at=get_datetime(f"{self.day(days)} 16:00")
				)
		rows = frappe.get_all(
			CHECK_IN, {"person": self.ben.name}, ["status", "notes", "collected_at"], order_by="arrived_on"
		)
		self.assertEqual([row.status for row in rows], [RELEASED] * 5)
		self.assertEqual(
			[row.notes for row in rows], [None, "The release was not recorded", None, None, None]
		)
		self.assertEqual(rows[1].collected_at, get_datetime(f"{self.day(2)} 00:00"))


class TestNotHereYet(GateTestCase):
	def get_waiting(self, session: str, user: str = GATE) -> list[str]:
		return [row["name"] for row in self.call(self.users[user], get_not_here_yet, session)]

	def test_a_camp_week_with_nights_waits_for_everyone_who_never_came(self):
		self.bens.db_set("cabin", make_cabin(room_name="Oak").name)
		rows = self.call(self.users[GATE], get_not_here_yet, self.week.name)
		self.assertEqual(
			rows,
			[
				{"registration": self.bens.name, "name": "Ben Testfamily", "cabin": "Oak"},
				{"registration": self.mias.name, "name": "Mia Testfamily", "cabin": None},
			],
		)
		with at(f"{self.day(-2)} 15:00"):
			[row] = self.arrive(self.bens)["arrived"]
		frappe.get_doc(CHECK_IN, row["check_in"]).save_by_code(status=RELEASED, collected_at=now_datetime())
		# At the dentist.
		self.assertEqual(self.get_waiting(self.week.name), ["Mia Testfamily"])
		with at(f"{self.day(-3)} 15:00"):
			self.assertEqual(self.get_waiting(self.week.name), [])
		self.assert_refused(self.users[GATE], NOT_FOUND, get_not_here_yet, "CSES-0000")

	def test_a_day_camp_waits_on_each_day(self):
		camp = self.make_day_camp()
		self.bens.db_set("status", "Cancelled")
		registration = self.register(self.ben, camp)
		with at(f"{self.day(-1)} 08:55"):
			self.arrive(registration)
			self.assertEqual(self.get_waiting(camp.name), [])
		self.assertEqual(self.get_waiting(camp.name), ["Ben Testfamily"])


class TestWhoMay(GateTestCase):
	def test_only_the_gate_and_the_director(self):
		for method, arguments in (
			(find_arrivals, ("Ben",)),
			(get_not_here_yet, (self.week.name,)),
			(check_in, ([self.bens.name], make_key())),
			(undo, ("CCIN-000001", "Why")),
			(confirm_place, (self.bens.name,)),
		):
			with self.subTest(method.__name__):
				self.assert_only((GATE, DIRECTOR), method, *arguments)

	def test_what_the_app_never_sends(self):
		for names in ([], "[]", "{}", [None], [["Ben"]], "null"):
			with self.subTest(names=names):
				self.assertRaises(
					(frappe.PermissionError, frappe.ValidationError),
					self.call,
					self.users[GATE],
					check_in,
					names,
					make_key(),
				)
