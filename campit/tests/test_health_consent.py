# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The end of the health form: what must be there, and the consent that is signed with it."""

from collections.abc import Iterable
from functools import partial

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.required_forms import DONE, mark_for_correction
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import NOT_REVIEWED, REVIEWED
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_health.review import review
from campit.health_form import (
	confirm_health_form,
	get_health_form,
	remove_medication,
	save_health_form,
	save_medication,
)
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_health_form import HEALTHY
from campit.tests.test_order_races import STRICT, RaceTestCase, run_at_once
from campit.tests.test_orders import make_key


class ConfirmTestCase(FormTestCase):
	"""Ben goes to Junior Week, which needs a Medical Consent at the end of his health form."""

	def setUp(self):
		super().setUp()
		frappe.local.request_ip = "192.0.2.7"
		self.consent = make_waiver(title="Medical Consent", with_health_form=1)
		self.key = make_key()

	def save(self, **values) -> str:
		return self.call(
			self.parent, save_health_form, self.ben, {**HEALTHY, **values}, self.read()["modified"]
		)

	def read(self) -> dict:
		return self.call(self.parent, get_health_form, self.ben)

	def sign(self, **values) -> dict:
		return {
			"form": self.consent.name,
			"registration": self.registration.name,
			"version": self.consent.version,
			"answers": {},
			"signer_name": "Anna Smith",
			"agreed": True,
			**values,
		}

	def confirm(self, *consents: dict, modified: str | None = None, user: str | None = None, **values) -> str:
		return self.call(
			user or self.parent,
			confirm_health_form,
			self.ben,
			self.key,
			list(consents),
			modified or self.read()["modified"],
			**values,
		)

	def assert_missing(self, *names: str, consents: Iterable[dict] = (), **values) -> None:
		before = self.read()["confirmed_on"]
		with self.assertRaisesRegex(frappe.ValidationError, "not finished"):
			self.confirm(*consents, **values)
		self.assertEqual(set(frappe.local.response.pop("health_errors")), set(names))
		self.assertEqual(self.read()["confirmed_on"], before)

	def get_profile(self):
		return frappe.get_doc("Cmp Health Profile", {"person": self.ben})

	def review(self) -> None:
		profile = self.get_profile()
		with self.set_user(make_user("Camp Nurse")):
			review(profile.name, REVIEWED, None, None, profile.version)

	def end_season(self) -> None:
		"""The family finished the form for an earlier season."""
		day = {"confirmed_by_family_on": add_days(nowdate(), -400)}
		frappe.db.set_value("Cmp Health Profile", {"person": self.ben}, day, update_modified=False)
		self.key = make_key()


class TestConfirm(ConfirmTestCase):
	def test_the_consent_is_shown_as_the_form_itself_is(self):
		[consent] = self.read()["consents"]
		self.assertEqual(
			(consent["name"], consent["registration"], consent["version"]),
			(self.consent.name, self.registration.name, 1),
		)
		self.assertEqual(consent["body"], self.consent.body)

	def test_the_form_ends_with_the_signature(self):
		self.save()
		self.confirm(self.sign())
		form = self.read()
		self.assertEqual((form["confirmed_on"], form["consents"]), (getdate(), []))
		self.assertTrue(form["waiting_for_nurse"])
		self.assertEqual(self.get_state(form=self.consent), DONE)
		# The waiver that has nothing to do with health still waits.
		self.assertNotEqual(self.get_state(), DONE)

	def test_each_thing_that_is_missing_is_named(self):
		self.save(has_allergies="Yes", otc_permission=None)
		self.assert_missing(
			"allergies", "allergy_severity", "needs_epinephrine", "otc_permission", self.consent.name
		)

	def test_an_empty_form_is_not_finished(self):
		with self.assertRaisesRegex(frappe.ValidationError, "not finished"):
			self.confirm(self.sign())
		missing = frappe.local.response.pop("health_errors")
		self.assertIn("has_allergies", missing)
		self.assertIn("emergency_contact_name", missing)
		self.assertFalse(frappe.db.exists("Cmp Health Profile", {"person": self.ben}))
		self.assertFalse(frappe.db.exists("Cmp Form Response", {"question_set": self.consent.name}))

	def test_a_bad_signature_finishes_nothing(self):
		self.save()
		for values, words in (
			({"signer_name": " "}, "full name"),
			({"agreed": False}, "I agree"),
			({"version": 0}, "text has changed"),
		):
			with self.subTest(values), self.assertRaisesRegex(frappe.ValidationError, words):
				self.confirm(self.sign(**values))
			self.assertIsNone(self.read()["confirmed_on"])

	def test_a_second_try_signs_once(self):
		before = self.save()
		after = self.confirm(self.sign(), modified=before)
		self.assertEqual(self.confirm(self.sign(), modified=before), after)
		self.assertEqual(frappe.db.count("Cmp Form Response", {"question_set": self.consent.name}), 1)

	def test_a_change_by_the_other_parent_is_read_first(self):
		before = self.save()
		self.save(has_special_diet="Yes", diet="Vegetarian")
		with self.assertRaisesRegex(frappe.ValidationError, "look at it again"):
			self.confirm(self.sign(), modified=before)

	def test_nobody_else_finishes_it(self):
		self.save()
		for user in (self.neighbor, self.lodger, make_user("Camp Office"), make_user("Camp Nurse")):
			with self.subTest(user), self.assertRaises(frappe.PermissionError):
				self.confirm(self.sign(), user=user)

	def test_a_child_without_a_camp_week_signs_nothing(self):
		frappe.db.set_value("Cmp Registration", self.registration.name, "status", "Cancelled")
		self.save()
		self.assertEqual(self.read()["consents"], [])
		self.confirm()
		self.assertEqual(self.read()["confirmed_on"], getdate())

	def test_a_consent_for_each_camp_week_is_signed_for_each(self):
		trip = make_waiver(title="Trip Consent", with_health_form=1, valid_for="Per Session")
		later = self.register(self.ben, make_open_session(start_date=add_days(nowdate(), 40), end_date=None))
		self.save()
		waiting = [(consent["name"], consent["registration"]) for consent in self.read()["consents"]]
		# One signature for the later camp week covers the earlier one too.
		self.assertEqual(
			waiting,
			[
				(self.consent.name, later.name),
				(trip.name, self.registration.name),
				(trip.name, later.name),
			],
		)
		signatures = [self.sign(form=form, registration=registration) for form, registration in waiting]
		self.assert_missing(trip.name, consents=signatures[:-1])
		self.confirm(*signatures)
		self.assertEqual(self.read()["consents"], [])

	def test_the_consent_of_a_later_season_waits_for_the_health_form_of_that_season(self):
		self.register_for(add_days(nowdate(), 900))
		self.save()
		self.assertEqual([row["registration"] for row in self.read()["consents"]], [self.registration.name])
		self.confirm(self.sign())
		self.assertEqual(self.read()["consents"], [])

	def test_the_same_facts_in_a_new_season_need_no_new_review(self):
		self.save()
		self.confirm(self.sign())
		self.review()
		self.end_season()
		self.confirm()
		self.assertEqual(
			(self.get_profile().review_status, self.get_profile().confirmed_by_family_on),
			(REVIEWED, getdate()),
		)
		self.save(has_conditions="Yes", conditions="Asthma")
		self.assertEqual(self.get_profile().review_status, NOT_REVIEWED)

	def test_a_consent_that_the_office_sends_back_waits_again(self):
		self.save()
		self.confirm(self.sign())
		response = frappe.db.get_value("Cmp Form Response", {"question_set": self.consent.name})
		with self.set_user(make_user("Camp Office")):
			mark_for_correction(response, "Please type your last name too.")
		[consent] = self.read()["consents"]
		self.assertEqual(consent["note"], "Please type your last name too.")


class TestNewSeason(ConfirmTestCase):
	"""Ben has two medicines from last season, and the nurse has read his form."""

	def setUp(self):
		super().setUp()
		self.save()
		self.pill, self.inhaler = self.add("Cetirizine"), self.add("Inhaler")
		self.confirm(self.sign())
		self.review()
		self.end_season()

	def add(self, name: str) -> str:
		values = {"medication_name": name, "dose": "1", "at_breakfast": 1}
		return self.call(self.parent, save_medication, self.ben, None, values, self.read()["modified"])[
			"medication"
		]

	def remove(self, medication: str) -> None:
		self.call(self.parent, remove_medication, self.ben, medication, self.read()["modified"])

	def keep_at_camp(self, medication: str, end_date: str):
		"""The nurse accepted *medication* for a camp week until *end_date*, and nobody gave it back."""
		week = make_open_session(title="Last Week", start_date=add_days(nowdate(), 90), end_date=None)
		place = self.register(self.ben, week)
		frappe.db.set_value("Cmp Session", week.name, {"start_date": end_date, "end_date": end_date})
		return make_medication(
			self.ben,
			family_medication=medication,
			registration=place.name,
			event=week.name,
			status="Accepted",
		)

	def test_the_family_looks_at_a_form_of_an_earlier_season_again(self):
		self.assertTrue(self.read()["is_due_again"])
		self.confirm(still_taken=[self.pill, self.inhaler])
		form = self.read()
		self.assertEqual((form["is_due_again"], form["confirmed_on"]), (False, getdate()))

	def test_a_form_that_was_never_finished_is_not_due_again(self):
		frappe.db.set_value("Cmp Health Profile", {"person": self.ben}, "confirmed_by_family_on", None)
		self.assertFalse(self.read()["is_due_again"])
		self.confirm()
		self.assertEqual(self.read()["confirmed_on"], getdate())

	def test_it_is_due_for_the_season_of_the_camp_week_that_comes(self):
		"""Not before that season, and 90 days before a camp week that is early in it."""
		profile = self.get_profile()
		for start, finished, is_due in (
			(add_days(nowdate(), 30), add_days(nowdate(), -1), False),
			(add_days(nowdate(), 30), add_days(get_renewal_day(add_days(nowdate(), 30)), -1), True),
			(add_days(nowdate(), 900), nowdate(), False),
		):
			with self.subTest(start):
				dates = {"start_date": start, "end_date": add_days(start, 5)}
				frappe.db.set_value("Cmp Session", self.session.name, dates)
				profile.db_set("confirmed_by_family_on", finished, update_modified=False)
				self.assertEqual(self.read()["is_due_again"], is_due)

	def test_each_medicine_needs_an_answer_and_the_refusal_names_it(self):
		self.assert_missing(self.pill, self.inhaler)
		self.assert_missing(self.inhaler, still_taken=[self.pill, "CMED-999999"])
		with self.assertRaises(frappe.ValidationError) as caught:
			self.confirm(still_taken=[self.pill])
		self.assertNotIn("Inhaler", f"{caught.exception} {frappe.local.response.pop('health_errors')}")
		self.confirm(still_taken=[self.pill, self.inhaler])
		# A second try finds the form finished, whatever it says.
		self.confirm()

	def test_nothing_changed_keeps_the_review_and_no_longer_does_not(self):
		self.confirm(still_taken=[self.pill, self.inhaler])
		self.assertEqual(self.get_profile().review_status, REVIEWED)
		self.end_season()
		self.remove(self.pill)
		self.assertEqual(self.get_profile().review_status, NOT_REVIEWED)
		self.confirm(still_taken=[self.inhaler])
		self.assertEqual([row["medication"] for row in self.read()["medications"]], [self.inhaler])

	def test_without_the_last_medicine_the_form_says_that_there_is_none(self):
		self.remove(self.pill)
		self.assertEqual(self.get_profile().takes_medications, "Yes")
		self.remove(self.inhaler)
		self.assertEqual(self.get_profile().takes_medications, "No")
		self.confirm(still_taken=[])
		self.assertEqual(self.read()["confirmed_on"], getdate())

	def test_a_medicine_that_was_never_given_back_last_season_goes_too(self):
		"""The camp keeps its copy with its words."""
		copy = self.keep_at_camp(self.pill, add_days(nowdate(), -200))
		rows = {row["medication"]: row for row in self.read()["medications"]}
		self.assertEqual(set(rows), {self.pill, self.inhaler})
		self.assertEqual((rows[self.pill]["can_edit"], rows[self.pill]["camp_status"]), (True, None))
		self.remove(self.pill)
		copy.reload()
		self.assertEqual((copy.family_medication, copy.medication_name), (None, "Cetirizine"))
		self.confirm(still_taken=[self.inhaler])

	def test_a_medicine_that_the_camp_has_now_stays(self):
		self.keep_at_camp(self.pill, nowdate())
		with self.assertRaisesRegex(frappe.ValidationError, "camp has this medicine"):
			self.remove(self.pill)

	def test_a_change_that_leaves_a_question_open_asks_for_each_medicine_all_the_same(self):
		self.call(self.parent, save_health_form, self.ben, {"has_conditions": "Yes"}, self.read()["modified"])
		self.assertTrue(self.read()["is_due_again"])
		self.assert_missing("conditions", self.pill, self.inhaler)

	def test_a_guardian_in_the_other_home_is_asked_the_same(self):
		"""In August, for a camp week in October. The father does not see the registration of the mother."""
		father = self.make_other_home()
		dates = {"start_date": "2027-10-08", "end_date": "2027-10-13"}
		frappe.db.set_value("Cmp Session", self.session.name, dates)
		self.get_profile().db_set("confirmed_by_family_on", "2027-06-10")
		with at("2027-08-10 12:00:00"):
			form = self.call(father, get_health_form, self.ben)
			self.assertEqual((form["is_due_again"], form["consents"]), (True, []))
			with self.assertRaisesRegex(frappe.ValidationError, "not finished"):
				self.confirm(user=father)
			self.assertEqual(set(frappe.local.response.pop("health_errors")), {self.pill, self.inhaler})

			# A step that leaves a question open takes nothing away from the home that registered.
			values = {"has_conditions": "Yes"}
			modified = self.call(father, save_health_form, self.ben, values, form["modified"])
			self.assertEqual(str(self.get_profile().confirmed_by_family_on), "2027-06-10")
			values = {"has_conditions": "No"}
			self.call(father, save_health_form, self.ben, values, modified)
			self.assertTrue(self.read()["is_due_again"])
			self.confirm(user=father, still_taken=[self.pill, self.inhaler])
			self.assertFalse(self.read()["is_due_again"])

			# A place that is cancelled asks for nothing.
			self.get_profile().db_set("confirmed_by_family_on", "2027-06-10")
			self.registration.db_set("status", "Cancelled")
			self.assertFalse(self.read()["is_due_again"])

	def make_other_home(self) -> str:
		"""The user of a father with whom Ben lives too."""
		user = make_user("Camp Family")
		father = make_person("Peter", 41, user=user)
		make_household("Otherhome", {father.name: "Adult", self.ben: "Child"})
		return user

	def test_the_consent_of_the_new_season_is_signed_with_it(self):
		frappe.db.set_value(
			"Cmp Form Response", {"question_set": self.consent.name}, "valid_until", "2020-08-31"
		)
		[consent] = self.read()["consents"]
		self.assertEqual(consent["name"], self.consent.name)
		taken = [self.pill, self.inhaler]
		self.assert_missing(self.consent.name, still_taken=taken)
		self.consent.reload().update({"body": "<p>A new text.</p>"}).save()
		with self.assertRaisesRegex(frappe.ValidationError, "text has changed"):
			self.confirm(self.sign(version=1), still_taken=taken)
		self.confirm(self.sign(), still_taken=taken)
		self.assertEqual(self.read()["consents"], [])

	def test_nobody_else_finishes_it_or_learns_which_medicines_there_are(self):
		for user in (self.neighbor, self.lodger, make_user("Camp Office")):
			with self.subTest(user), self.assertRaises(frappe.PermissionError):
				self.confirm(user=user, still_taken=[])
			self.assertNotIn("health_errors", frappe.local.response)


class TestAtOnce(RaceTestCase):
	def test_two_first_saves_make_one_health_form(self):
		modes = (False, True) if frappe.db.sql("show variables like %s", STRICT) else (False,)
		for is_strict in modes:
			with self.subTest(is_strict=is_strict):
				user, [ben] = self.make_family("Ben")
				self.addCleanup(self.delete_health_form, ben.name)
				frappe.db.commit()

				def save(values: dict, user=user, person=ben.name) -> str:
					frappe.set_user(user)
					return save_health_form(person, values)

				taps = [partial(save, HEALTHY)] * 2
				other = partial(save, {"has_special_diet": "Yes", "diet": "Vegetarian"})
				results = run_at_once(*taps, other, is_strict=is_strict)
				frappe.db.rollback()
				self.assertEqual(frappe.db.count("Cmp Health Profile", {"person": ben.name}), 1)
				# The tap that came first wins, and nobody loses an answer without a word.
				refused = [result for result in results if isinstance(result, Exception)]
				self.assertIn(len(refused), (1, 2), results)
				for refusal in refused:
					self.assertRegex(str(refusal), "look at it again")

	def delete_health_form(self, person: str) -> None:
		frappe.db.delete("Cmp Health Profile", {"person": person})
		frappe.db.commit()
