# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Camp weeks: their rules, what a new one starts with, Frappe's Duplicate and who may open them."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_session.cmp_session import CmpSession, get_new_session_defaults
from campit.cmp_camp.test_questions import make_form
from campit.tests.people import make_user

CAN_SEND = "campit.cmp_camp.doctype.cmp_session.cmp_session.can_send_email"
MONEY_TYPES = ("Currency", "Percent")


def make_session(**values):
	start_date = add_days(nowdate(), 30)
	session = {
		"doctype": "Cmp Session",
		"title": "Junior Week " + frappe.generate_hash(length=6),
		"session_type": "Resident Week",
		"start_date": start_date,
		"end_date": add_days(start_date, 5),
		**values,
	}
	return frappe.get_doc(session)


def set_camp_type(camp_type: str | None):
	frappe.db.set_single_value("Cmp Settings", "camp_type", camp_type)
	frappe.clear_document_cache("Cmp Settings")


def get_names(rows: list, field: str = "selection") -> list[str]:
	return [row[field] if isinstance(row, dict) else row.get(field) for row in rows]


class TestCmpSession(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The rollback restores the database, not the cache.
		cls.addClassCleanup(frappe.clear_document_cache, "Cmp Settings")
		# A test site has no email account, and publishing asks for one.
		cls.enterClassContext(patch(CAN_SEND, return_value=True))

	def assert_refused(self, session, *words: str):
		with self.assertRaises(frappe.ValidationError) as refusal:
			session.save()
		steps = refusal.exception.args[0]
		steps = [steps] if isinstance(steps, str) else steps
		self.assertEqual(len(steps), len(words), steps)
		for step, word in zip(steps, words, strict=True):
			self.assertIn(word, step)

	def test_a_camp_of_one_day_needs_no_last_day(self):
		session = make_session(end_date=None).insert()

		self.assertEqual(str(session.end_date), str(session.start_date))

	def test_a_day_camp_without_a_time_to_leave_is_told_once(self):
		def get_words(values: dict) -> list[str]:
			frappe.clear_messages()
			session.update(values).save()
			return [row["message"] for row in frappe.get_message_log() if "Leave At" in row["message"]]

		session = make_session(end_time=None)
		self.assertEqual(get_words({}), [])
		self.assertEqual(len(get_words({"session_type": "Day Camp Week"})), 1)
		self.assertEqual(get_words({"capacity": 20}), [])
		self.assertEqual(get_words({"end_time": "16:00:00"}), [])
		self.assertEqual(len(get_words({"end_time": None})), 1)

	def test_each_pair_in_the_wrong_order_is_refused(self):
		start = add_days(nowdate(), 30)
		for values in (
			{"start_date": start, "end_date": add_days(start, -1)},
			{"end_date": None, "start_time": "15:00:00", "end_time": "09:00:00"},
			{
				"sign_ups_open_on": f"{add_days(start, -5)} 09:00:00",
				"sign_ups_close_on": f"{add_days(start, -9)} 09:00:00",
			},
			{"min_age": 12, "max_age": 9},
			{"min_grade": "Grade 8", "max_grade": "Grade 3"},
		):
			with self.subTest(values=values):
				self.assertRaises(frappe.ValidationError, make_session(**values).insert)

	def test_pairs_in_order_and_open_ends_pass(self):
		# Arrive in the afternoon, leave in the morning of a later day; one limit alone.
		make_session(start_time="15:00:00", end_time="09:00:00", min_age=12, max_age=0).insert()
		make_session(min_grade="Kindergarten", max_grade="Grade 12").insert()
		make_session(max_grade="Grade 3").insert()

	def test_no_part_has_more_places_than_the_camp_week(self):
		for values in (
			{"capacity": 40, "female_capacity": 41},
			{"capacity": 40, "male_capacity": 41},
			{"capacity": 40, "selections": [{"selection": "Camper", "capacity": 41}]},
			{"gender": "Female", "male_capacity": 10},
			{"gender": "Male", "female_capacity": 10},
		):
			with self.subTest(values=values):
				self.assertRaises(frappe.ValidationError, make_session(**values).insert)

		make_session(
			capacity=40,
			female_capacity=30,
			male_capacity=30,
			selections=[
				{"selection": "Camper", "capacity": 40},
				{"selection": "Counselor", "capacity": 50, "is_staff": 1},
			],
		).insert()
		# 0 is no limit, so there is nothing to be above.
		make_session(capacity=0, female_capacity=30).insert()

	def test_a_selection_is_there_only_once(self):
		session = make_session(selections=[{"selection": "Camper"}, {"selection": " camper "}])

		self.assertRaises(frappe.ValidationError, session.insert)

	def test_a_camp_week_with_nothing_missing_is_published(self):
		make_session(publish=1, capacity=40).insert()

	def test_each_missing_step_refuses_with_its_own_sentence_and_link(self):
		yesterday = add_days(nowdate(), -1)
		for values, word in (
			({"capacity": 0}, "no Capacity"),
			({"start_date": add_days(yesterday, -5), "end_date": yesterday}, "is over"),
		):
			session = make_session(**{"capacity": 40, **values}).insert()
			session.publish = 1
			with self.subTest(word):
				self.assert_refused(session, word)

		with patch(CAN_SEND, return_value=False):
			self.assert_refused(make_session(publish=1, capacity=40), "/desk/email-account")
		with self.change_settings("Cmp Settings", payment_mode="Online", payment_gateway=None):
			self.assert_refused(make_session(publish=1, capacity=40), "/desk/cmp-settings")

	def test_every_missing_step_is_named_at_once(self):
		session = make_session(publish=1, title="<b>Week</b>")

		with patch(CAN_SEND, return_value=False):
			self.assert_refused(session, "Email Account", "&lt;b&gt;Week&lt;/b&gt;")

	def test_a_published_week_can_change_and_only_publishing_is_checked(self):
		session = make_session(publish=1, capacity=40).insert()

		with patch(CAN_SEND, return_value=False):
			session.capacity = 0
			session.save()

	def test_a_sample_waiver_that_waits_is_named_and_stops_nothing(self):
		frappe.db.set_value("Cmp Question Set", {"is_sample": 1}, "is_sample", 0)
		waiver = {
			"title": "Swim & Climb",
			"kind": "Waiver",
			"body": "I agree.",
			"needed_for": "Every Camper",
		}
		waiver = make_form(**waiver, questions=[], is_active=0, is_sample=1)
		frappe.clear_messages()
		make_session(publish=1, capacity=40).insert()
		[message] = frappe.get_message_log()
		self.assertIn("Swim &amp; Climb", message.message)
		self.assertIn(f"/{waiver.name}", message.message)

		waiver.update({"is_active": 1}).save()
		frappe.clear_messages()
		make_session(publish=1, capacity=40).insert()
		self.assertFalse(frappe.get_message_log())

	def test_the_sample_camp_needs_no_email_account(self):
		with patch(CAN_SEND, return_value=False), patch.dict(frappe.flags, {"campit_sample": True}):
			make_session(publish=1, capacity=40).insert()
			self.assert_refused(make_session(publish=1), "no Capacity")

	def test_publishing_asks_the_check_before_opening(self):
		session = make_session().insert()
		with patch.object(CmpSession, "check_before_opening") as check:
			session.publish = 1
			session.save()
			session.save()

		check.assert_called_once()

	def test_a_new_form_starts_with_the_rows_of_its_type(self):
		set_camp_type("Day Camp")
		defaults = get_new_session_defaults()

		self.assertEqual(defaults["session_type"], "Day Camp Week")
		self.assertEqual(get_names(defaults["selections"]), ["Camper", "Counselor", "Volunteer"])
		self.assertEqual([row["is_staff"] for row in defaults["selections"]], [0, 1, 1])
		self.assertEqual(get_names(defaults["items"], "item"), ["Before Care", "After Care"])

		for session_type, names in (
			("Resident Week", ["Camper", "Counselor", "Volunteer"]),
			("Family Camp", ["Adult", "Child", "Infant", "Volunteer"]),
			("Weekend", ["Volunteer"]),
			("Retreat", ["Volunteer"]),
		):
			with self.subTest(session_type=session_type):
				defaults = get_new_session_defaults(session_type)
				self.assertEqual(get_names(defaults["selections"]), names)
				self.assertEqual(defaults["items"], [])

		set_camp_type("Several Kinds")
		self.assertIsNone(get_new_session_defaults()["session_type"])

	def test_a_file_of_camp_weeks_gets_the_rows_and_no_second_copy(self):
		set_camp_type("Day Camp")
		with patch.dict(frappe.flags, {"in_import": True}):
			session = make_session(session_type=None).insert()
			own = make_session(selections=[{"selection": "Leader"}]).insert()
			again = make_session(title=session.title, session_type=None)
			self.assertRaises(frappe.ValidationError, again.insert)

		self.assertEqual(session.session_type, "Day Camp Week")
		self.assertEqual(get_names(session.items, "item"), ["Before Care", "After Care"])
		self.assertEqual(get_names(own.selections), ["Leader"])

	def test_duplicate_copies_the_week_and_leaves_it_unpublished(self):
		original = make_session(
			publish=1,
			capacity=60,
			selections=[{"selection": "Camper", "price": 250, "capacity": 50}],
			items=[{"item": "Shirt", "price": 10, "quantity_needed": 60, "is_limited": 1}],
			discounts=[{"kind": "Code", "code": "EARLY", "percent": 10}],
			schedule=[{"description": "Breakfast", "audience": "Everyone", "start": f"{nowdate()} 08:00:00"}],
		).insert()
		original.db_set("copied_from", make_session().insert().name)

		# As the Duplicate button does: fields marked "no copy" stay behind.
		copy = frappe.copy_doc(frappe.get_doc("Cmp Session", original.name), ignore_no_copy=False)
		copy.insert()

		self.assertNotEqual(copy.name, original.name)
		self.assertFalse(copy.publish)
		self.assertFalse(copy.copied_from)
		self.assertEqual(copy.capacity, 60)
		for table, field in (
			("selections", "selection"),
			("items", "item"),
			("discounts", "code"),
			("schedule", "description"),
		):
			with self.subTest(table=table):
				self.assertEqual(get_names(copy.get(table), field), get_names(original.get(table), field))
		self.assertEqual(copy.selections[0].price, 250)
		# A duplicate gets no preset rows on top of its own.
		self.assertEqual(len(copy.selections), 1)

	def test_a_line_of_the_schedule_says_when_and_for_whom(self):
		cabin = make_cabin().name
		day = add_days(nowdate(), 30)
		start, end = f"{day} 10:00:00", f"{day} 11:00:00"
		for values, words in (
			({"start": start, "audience": "Cabin"}, "row 1: choose the cabin"),
			({"audience": "Everyone"}, "row 1: enter when it starts"),
			({"start": end, "end": start, "audience": "Everyone"}, "row 1"),
		):
			with self.subTest(words), self.assertRaises(frappe.ValidationError) as refusal:
				make_session(schedule=[{"description": "Canoeing", **values}]).insert()
			self.assertIn(words, str(refusal.exception))

		schedule = [
			{"description": "Monday", "is_header": 1},
			{"description": "Canoeing", "start": start, "end": end, "audience": "Cabin", "cabin": cabin},
			{"description": "Breakfast", "start": start, "audience": "Everyone", "cabin": cabin},
		]
		session = make_session(schedule=schedule).insert()
		self.assertEqual([row.cabin for row in session.schedule], [None, cabin, None])

	def test_the_office_hears_of_lines_that_no_counselor_sees(self):
		line = {
			"description": "Breakfast",
			"audience": "Everyone",
			"start": f"{add_days(nowdate(), 30)} 08:00:00",
		}
		session = make_session(schedule=[line]).insert()
		frappe.clear_messages()
		session.save()
		self.assertEqual(frappe.get_message_log(), [])

		session.start_date = add_days(nowdate(), 31)
		session.save()
		self.assertIn("not on a day of this camp week: 1.", str(frappe.get_message_log()))

	def test_money_shows_only_where_the_camp_takes_money(self):
		for doctype in (
			"Cmp Session",
			"Cmp Session Selection",
			"Cmp Session Item",
			"Cmp Session Discount",
		):
			for field in frappe.get_meta(doctype).fields:
				if field.fieldtype in MONEY_TYPES or field.fieldname in ("gl_code", "discounts"):
					with self.subTest(doctype=doctype, field=field.fieldname):
						self.assertIn("campit_paid", field.depends_on or "")

	def test_the_office_edits_camp_weeks_and_the_nurse_reads_them(self):
		session = make_session().insert()
		for profile, rights in (
			("Camp Office", ["read", "write", "create", "import", "delete"]),
			("Camp Nurse", ["read"]),
			("Camp Treasurer", []),
			("Camp Counselor", []),
			("Camp Family", []),
		):
			user = make_user(profile)
			with self.subTest(profile=profile):
				self.assertEqual(
					[
						right
						for right in ("read", "write", "create", "import", "delete")
						if frappe.has_permission("Cmp Session", right, doc=session, user=user)
					],
					rights,
				)

		with self.set_user(make_user("Camp Family")):
			self.assertRaises(frappe.PermissionError, get_new_session_defaults)
