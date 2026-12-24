# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paper of a camp week: what stands on the roster, the schedule, the pickup sheet and the packet, and what never."""

import base64
import random
import re
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.utils import nowdate
from PIL import Image

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.prints import (
	get_camp_pickup_sheet,
	get_camp_roster,
	get_camp_schedule,
)
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.review import review
from campit.cmp_staff.duty import DIRECTOR, NURSE
from campit.tests.people import make_household, make_person
from campit.tests.test_arrive import GateTestCase
from campit.tests.test_photos import get_picture

SESSION = "Cmp Session"
ROSTER, SCHEDULE = "Camp Cabin Roster", "Camp Daily Schedule"
PICKUP, PACKET = "Camp Pickup Sheet", "Camp Session Packet"
PRIVATE = "For staff of this camp week. Please shred it after camp."
# On no paper of a camp week: a diagnosis or a medicine, why someone must not take a child, and who it is.
SECRET, REASON, WANTED = "Zebrafish", "Quaggaverdict", "Zebulon Quagga"


class PrintsTestCase(GateTestCase):
	"""Ben sleeps in Wren with the counselor of the test, and Mia has no cabin yet."""

	def setUp(self):
		super().setUp()
		self.wren = make_cabin(room_name="Wren of the Test").name
		self.bens.db_set({"cabin": self.wren, "swim_level": "Swimmer", "bed_label": "3 lower"})
		self.place.db_set("cabin", self.wren)

	def print(self, name: str, user: str = DIRECTOR, week: Document | None = None) -> str:
		"""What stands on the paper, without the styles."""
		page = self.call(self.users[user], frappe.get_print, SESSION, (week or self.week).name, name)
		return re.sub(r"<style>.*?</style>", "", page, flags=re.DOTALL)

	def ask(self, method, user: str = DIRECTOR, week: Document | None = None) -> dict:
		return self.call(self.users[user], method, SESSION, (week or self.week).name)

	def finish_form(self, person: Document, **values) -> Document:
		values = {"has_allergies": "No", **values}
		return make_profile(person.name, confirmed_by_family_on=nowdate(), **values)

	def give_photo(self, person: Document, content: bytes) -> str:
		file = {"doctype": "File", "file_name": f"{person.first_name}.jpg", "is_private": 1}
		photo = frappe.get_doc({**file, "content": content}).insert().file_url
		person.db_set("photo", photo)
		return photo


class TestRoster(PrintsTestCase):
	def test_what_a_counselor_needs_to_know(self):
		allergy = {"has_allergies": "Yes", "allergies": "Bees", "food_allergies": "Peanuts & milk"}
		allergy |= {"allergy_severity": "Severe", "needs_epinephrine": "Yes"}
		self.finish_form(self.ben, has_special_diet="Yes", diet="Vegetarian", **allergy)
		self.ben.db_set("photo_permission", "Not Allowed")
		page = self.print(ROSTER)
		for words in (
			"Ben Testfamily",
			"Age 9",
			"Bed: 3 lower",
			"Swimmer",
			"Epinephrine",
			"Severe allergy",
			"Allergies: Bees",
			"Food allergies: Peanuts &amp; milk",
			"Diet: Vegetarian",
			"No photos",
			"Staff: Micah Testfamily (Counselor)",
			# Mia has no health form.
			"Allergies not known",
			PRIVATE,
		):
			with self.subTest(words):
				self.assertIn(words, page)

	def test_a_cabin_a_page_and_who_has_none_last(self):
		robin = make_cabin(room_name="Robin of the Test").name
		self.register(make_person("Tom", 10), cabin=robin)
		self.register(make_person("Ada", 10)).db_set("status", "Waitlisted")
		roster = self.ask(get_camp_roster)
		self.assertEqual(
			[(cabin["cabin"], [camper.name for camper in cabin["campers"]]) for cabin in roster["cabins"]],
			[(robin, ["Tom Testfamily"]), (self.wren, ["Ben Testfamily"]), (None, ["Mia Testfamily"])],
		)
		page = self.print(ROSTER)
		self.assertEqual(page.count("camp-next-page"), 2)
		self.assertIn("Without a Cabin", page)
		self.assertNotIn("Ada Testfamily", page)

	def test_a_bigger_camp_asks_the_database_no_more_often(self):
		def count() -> int:
			with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
				self.ask(get_camp_roster)
			return sql.call_count

		# The first one fills the caches of Frappe.
		_first, before = count(), count()
		for number in range(6):
			child = make_person(f"Kid{number}", 9)
			home = make_household("Oakdale", {make_person("Vera", 50).name: ADULT, child.name: CHILD})
			self.register(child, household=home.name)
		self.assertEqual(count(), before)

	def test_no_diagnosis_and_no_medicine_on_any_paper(self):
		profile = self.finish_form(
			self.ben,
			has_conditions="Yes",
			conditions=SECRET,
			medical_notes=SECRET,
			has_activity_limits="Yes",
			activity_limits=SECRET,
			physician_name=SECRET,
		)
		make_medication(self.ben.name, medication_name=SECRET)
		for step in ("before the review", "after it"):
			for name in (ROSTER, SCHEDULE, PICKUP, PACKET):
				with self.subTest(name, step=step):
					self.assertNotIn(SECRET, self.print(name))
			if step == "before the review":
				self.assertIn("Ask the nurse about activity limits.", self.print(ROSTER))
				values = ("Reviewed", "Sits in front", "No swimming", profile.reload().version)
				self.call(self.users[NURSE], review, profile.name, *values)
		page = self.print(ROSTER, NURSE)
		self.assertIn("Activity limits: No swimming", page)
		self.assertIn("Note from the nurse: Sits in front", page)

	def test_a_camp_week_without_campers(self):
		week = self.make_running_week("Later Week", 30, 35)
		self.assertIn("Nobody has a confirmed place", self.print(ROSTER, week=week))
		self.assertIn("No child of this camp week needs an adult", self.print(PICKUP, week=week))
		self.assertIn("This camp week has no schedule yet.", self.print(SCHEDULE, week=week))
		self.assertIn("Nobody has a confirmed place", self.print(PACKET, week=week))


class TestSchedule(PrintsTestCase):
	def plan(self, *lines: tuple) -> None:
		"""*lines* are (day, from, to, what, whose, cabin)."""
		rows = [
			{
				"start": f"{self.day(day)} {start}:00",
				"end": f"{self.day(day)} {end}:00" if end else None,
				"description": text,
				"audience": audience,
				"cabin": cabin,
			}
			for day, start, end, text, audience, cabin in lines
		]
		self.week.reload().update({"schedule": rows}).save()

	def test_a_page_a_day_with_a_column_for_each_time(self):
		robin = make_cabin(room_name="Robin of the Test").name
		self.plan(
			(0, "08:00", "08:30", "Breakfast", "Everyone", None),
			(0, "10:00", "11:00", "Archery", "Cabin", robin),
			(0, "10:00", "11:00", "Canoes", "Cabin", self.wren),
			(0, "11:00", "12:00", "Canoes", "Cabin", robin),
			(1, "07:00", None, "Staff & leaders", "Staff", None),
		)
		first, second = self.ask(get_camp_schedule)["days"]
		self.assertEqual([line.description for line in first["lines"]], ["Breakfast"])
		[table] = first["tables"]
		self.assertEqual([moment["start"].hour for moment in table["times"]], [10, 11])
		cells = {
			row["cabin"]: [[line.description for line in cell] for cell in row["cells"]]
			for row in table["cabins"]
		}
		self.assertEqual(cells, {robin: [["Archery"], ["Canoes"]], self.wren: [["Canoes"], []]})
		self.assertEqual((len(second["lines"]), second["tables"]), (1, []))

		page = self.print(SCHEDULE)
		self.assertEqual(page.count("camp-next-page"), 1)
		self.assertIn("Staff &amp; leaders", page)
		# Nobody's name is on it, so it may hang on a door.
		self.assertNotIn("Testfamily", page)
		self.assertNotIn(PRIVATE, page)

	def test_a_long_day_gets_smaller_words(self):
		lines = [
			(0, f"{6 + number // 4:02}:{number % 4 * 15:02}", None, "Bell", "Everyone", None)
			for number in range(25)
		]
		self.plan(*lines[:24])
		self.assertNotIn('class="camp-dense"', self.print(SCHEDULE))
		self.plan(*lines)
		self.assertIn('class="camp-dense"', self.print(SCHEDULE))

	def test_many_times_go_on_below(self):
		self.plan(
			*((0, f"{hour:02}:00", f"{hour:02}:30", "Hike", "Cabin", self.wren) for hour in range(8, 16))
		)
		[day] = self.ask(get_camp_schedule)["days"]
		self.assertEqual([len(table["times"]) for table in day["tables"]], [6, 2])


class TestPickupSheet(PrintsTestCase):
	def get_campers(self) -> dict[str, dict]:
		return {row["name"]: row for row in self.ask(get_camp_pickup_sheet)["campers"]}

	def get_adults(self, name: str) -> list[str]:
		return [adult["person_name"] for adult in self.get_campers()[name]["adults"]]

	def test_who_may_take_whom(self):
		add_pickup(self.home, "Rosa Diaz", phone="555 234 0142", notes="Blue car")
		self.assertEqual(self.get_adults("Ben Testfamily"), ["Lea Testfamily", "Dan Testfamily", "Rosa Diaz"])
		page = self.print(PICKUP)
		self.assertIn("Rosa Diaz", page)
		self.assertIn("Blue car", page)
		self.assertIn(PRIVATE, page)
		# The gate has no phone number either.
		self.assertNotIn("0142", page)
		self.assertNotIn("STOP", page)

	def test_a_parent_who_must_not_take_the_child_is_missing_beside_the_stop(self):
		restrict(self.ben.name, self.dan.name, description="Drives a red truck", reason=REASON)
		self.assertEqual(self.get_adults("Ben Testfamily"), ["Lea Testfamily"])
		self.assertEqual(self.get_adults("Mia Testfamily"), ["Lea Testfamily", "Dan Testfamily"])
		page = self.print(PICKUP)
		self.assertEqual(page.count("STOP. Look at this first."), 1)
		for words in (
			"This person must not take Ben Testfamily",
			"Drives a red truck",
			"Keep the child, and call the director.",
			"Don&#39;t show this to the adult.",
		):
			with self.subTest(words):
				self.assertIn(words, page.replace("Don't", "Don&#39;t"))

	def test_never_the_name_or_the_reason_of_a_restriction(self):
		photo = self.give_photo(make_person("Zebulon", 50), get_picture((40, 40)))
		restriction = restrict(
			self.ben.name, restricted_name=WANTED, description="Tall", reason=REASON, photo=photo
		)
		for name in (PICKUP, PACKET):
			page = self.print(name)
			self.assertIn("Tall", page)
			for secret in (WANTED, "Zebulon", REASON, restriction.name, photo):
				with self.subTest(name, secret=secret):
					self.assertNotIn(secret, page)

	def test_nobody_on_the_list(self):
		restrict(self.ben.name, self.lea.name)
		restrict(self.ben.name, self.dan.name)
		self.assertEqual(self.get_adults("Ben Testfamily"), [])
		self.assertIn("Nobody is on the pickup list. Call the director.", self.print(PICKUP))

	def test_a_child_goes_home_with_the_group_only_without_a_stop(self):
		leader = make_person("Timothy", 45)
		values = {"leader": leader.name, "travels_together": 1, "status": "Closed"}
		group = make_group(self.week, organization=make_organization("Hill Chapel").name, **values)
		kids = [make_person(name, 9) for name in ("Kim", "Kit")]
		for kid in kids:
			self.register(kid, group_reservation=group.name)
		restrict(kids[0].name, restricted_name=WANTED, description="Tall")
		campers = self.get_campers()
		self.assertEqual(
			[campers[f"{name} Testfamily"]["travels_with"] for name in ("Kim", "Kit")], [None, "Hill Chapel"]
		)
		self.assertIn("Goes home with Hill Chapel", self.print(PICKUP))

	def test_adults_are_only_counted(self):
		self.register(make_person("Abel", 44))
		self.assertEqual(self.get_campers().keys(), {"Ben Testfamily", "Mia Testfamily"})
		self.assertIn("not on this sheet: 1", self.print(PICKUP))

	def test_by_last_name_as_the_families_stand_there(self):
		child = make_person("Zoe", 9, last_name="Adams")
		self.register(child)
		self.assertEqual(list(self.get_campers()), ["Zoe Adams", "Ben Testfamily", "Mia Testfamily"])


class TestPacket(PrintsTestCase):
	def test_all_that_a_morning_without_a_network_needs(self):
		self.week.reload().append(
			"schedule",
			{"start": f"{nowdate()} 08:00:00", "description": "Breakfast", "audience": "Everyone"},
		)
		self.week.save()
		page = self.print(PACKET)
		# Ben, Mia and the counselor.
		self.assertEqual(page.count('<div class="camp-box">'), 3)
		for words in ("Wren", "Micah Testfamily", "Pickup Sheet", "Who takes them home?", "Breakfast"):
			with self.subTest(words):
				self.assertIn(words, page)
		self.assertNotIn('<div class="camp-box">', self.print(ROSTER))

	def test_a_photo_is_small_and_inside_the_paper(self):
		"""120 campers with three adults each are 480 photos, and the whole packet stays under 20 MB."""
		size = (1200, 900)
		noise = random.Random(7).randbytes(size[0] * size[1] * 3)
		content = BytesIO()
		Image.frombytes("RGB", size, noise).save(content, "JPEG")
		photo = self.give_photo(self.ben, content.getvalue())
		page = self.print(PACKET)
		self.assertNotIn(photo, page)
		pictures = re.findall(r'src="data:image/jpeg;base64,([^"]+)"', page)
		# In the roster and on the pickup sheet.
		self.assertEqual(len(pictures), 2)
		self.assertLess(len(base64.b64decode(pictures[0])), 20_000)
