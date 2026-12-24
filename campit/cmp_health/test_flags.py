# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What staff may know about someone's health, and everything that they may not."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import FOLLOW_UP
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_health.flags import SHOWN, get_flags
from campit.cmp_health.test_review import FACTS, ReviewTestCase, change_as_family


class TestFlags(ReviewTestCase):
	def get_flags(self, **options) -> dict:
		return get_flags([self.anna.name], **options)[self.anna.name]

	def test_someone_without_a_health_form_is_not_known_and_not_without_allergies(self):
		flags = get_flags([self.ben.name])[self.ben.name]
		self.assertIsNone(flags["has_allergies"])
		self.assertIsNone(flags["needs_epinephrine"])
		self.assertEqual((flags["is_confirmed"], flags["is_reviewed"]), (False, False))
		self.assertEqual(set(flags), set(self.get_flags()))

	def test_the_warnings_show_before_the_nurse_has_looked(self):
		flags = self.get_flags()
		self.assertEqual(
			{field: flags[field] for field in SHOWN},
			{
				"allergies": "Bee stings",
				"food_allergies": "Peanuts",
				"allergy_severity": "Severe",
				"needs_epinephrine": True,
				"diet": "Vegetarian",
			},
		)
		self.assertEqual((flags["has_allergies"], flags["is_reviewed"]), (True, False))
		change_as_family(self.profile, has_allergies="No")
		self.assertEqual(
			(self.get_flags()["has_allergies"], self.get_flags()["needs_epinephrine"]), (False, None)
		)

	def test_no_other_field_is_returned(self):
		"""Each fact of the family is looked for by itself, also after a review and a change."""
		make_medication(self.anna.name, medication_name="Valproate", reason="Seizures")
		self.review(FOLLOW_UP, "Rest at noon", "No swimming alone", question="How often are the seizures?")
		self.review(note="Rest at noon", limits="No swimming alone")
		change_as_family(
			self.profile, activity_limits="No diving and no climbing", conditions="Epilepsy, mild"
		)
		text = frappe.as_json(self.get_flags())
		for field, value in FACTS.items():
			if field in SHOWN or value == "Yes":
				continue
			with self.subTest(field):
				self.assertNotIn(value, text)
				self.assertNotIn(f'"{field}"', text)
		for value in ("climbing", "Valproate", "Seizures", "seizures"):
			self.assertNotIn(value, text)
		self.assertIn("Rest at noon", text)

	def test_a_warning_that_the_family_takes_back_stays_until_the_nurse_agrees(self):
		self.review(note="Keeps an EpiPen in the red bag")
		self.assertEqual(self.get_flags()["before_change"], {})
		change_as_family(self.profile, food_allergies=None, allergy_severity="Mild", needs_epinephrine="No")
		flags = self.get_flags()
		self.assertEqual(
			flags["before_change"],
			{"food_allergies": "Peanuts", "allergy_severity": "Severe", "needs_epinephrine": True},
		)
		self.assertEqual((flags["food_allergies"], flags["needs_epinephrine"]), (None, False))
		self.assertEqual(
			(flags["is_reviewed"], flags["staff_note"]), (False, "Keeps an EpiPen in the red bag")
		)

		self.review(FOLLOW_UP, question="Is that right?")
		self.assertEqual(self.get_flags()["before_change"]["food_allergies"], "Peanuts")
		self.review()
		self.assertEqual(self.get_flags()["before_change"], {})

	def test_new_activity_limits_say_ask_the_nurse_and_nothing_more(self):
		self.assertTrue(self.get_flags()["ask_nurse"])
		self.review(limits="No diving")
		self.assertFalse(self.get_flags()["ask_nurse"])
		for values in ({"activity_limits": "No climbing"}, {"has_activity_limits": "No"}):
			with self.subTest(values):
				change_as_family(self.profile, **values)
				flags = self.get_flags()
				self.assertEqual((flags["ask_nurse"], flags["staff_activity_limits"]), (True, "No diving"))

	def test_an_old_form_is_not_confirmed_and_warns_all_the_same(self):
		first_day = add_days(nowdate(), 20)
		renewal_day = get_renewal_day(first_day)
		for days, is_confirmed in ((-1, False), (0, True)):
			with self.subTest(days):
				day = add_days(renewal_day, days)
				frappe.db.set_value("Cmp Health Profile", self.profile.name, "confirmed_by_family_on", day)
				flags = self.get_flags(start_date=first_day)
				self.assertEqual((flags["is_confirmed"], flags["food_allergies"]), (is_confirmed, "Peanuts"))

	def test_no_one_reads_the_flags_over_the_web(self):
		self.assertNotIn(get_flags, frappe.whitelisted)
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			get_flags([self.anna.name, self.ben.name])
		self.assertLessEqual(sql.call_count, 2, "One query for a whole camp week")
