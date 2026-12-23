# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Camp weeks: their rules, what a new one starts with, Frappe's Duplicate and who may open them."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_session.cmp_session import CmpSession, get_new_session_defaults
from campit.tests.people import make_user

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

	def test_a_camp_of_one_day_needs_no_last_day(self):
		session = make_session(end_date=None).insert()

		self.assertEqual(str(session.end_date), str(session.start_date))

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
			("Family Camp", ["Adult", "Child", "Infant"]),
			("Weekend", []),
			("Retreat", []),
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
			schedule=[{"description": "Breakfast", "audience": "Everyone"}],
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
			("Camp Office", ["read", "write", "create", "import"]),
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
						for right in ("read", "write", "create", "import")
						if frappe.has_permission("Cmp Session", right, doc=session, user=user)
					],
					rights,
				)

		with self.set_user(make_user("Camp Family")):
			self.assertRaises(frappe.PermissionError, get_new_session_defaults)
