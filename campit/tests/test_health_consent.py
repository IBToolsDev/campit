# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The end of the health form: what must be there, and the consent that is signed with it."""

from collections.abc import Iterable
from functools import partial

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.required_forms import DONE, mark_for_correction
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import NOT_REVIEWED, REVIEWED
from campit.cmp_health.review import review
from campit.health_form import confirm_health_form, get_health_form, save_health_form
from campit.tests.people import make_user
from campit.tests.test_health_form import HEALTHY
from campit.tests.test_order_races import STRICT, RaceTestCase, run_at_once
from campit.tests.test_orders import make_key


class TestConfirm(FormTestCase):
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

	def confirm(self, *consents: dict, modified: str | None = None, user: str | None = None) -> str:
		return self.call(
			user or self.parent,
			confirm_health_form,
			self.ben,
			self.key,
			list(consents),
			modified or self.read()["modified"],
		)

	def assert_missing(self, *names: str, consents: Iterable[dict] = ()) -> None:
		with self.assertRaisesRegex(frappe.ValidationError, "not finished"):
			self.confirm(*consents)
		self.assertEqual(set(frappe.local.response.pop("health_errors")), set(names))
		self.assertIsNone(self.read()["confirmed_on"])

	def get_profile(self):
		return frappe.get_doc("Cmp Health Profile", {"person": self.ben})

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
		profile = self.get_profile()
		with self.set_user(make_user("Camp Nurse")):
			review(profile.name, REVIEWED, None, None, profile.version)
		frappe.db.set_value(
			"Cmp Health Profile", profile.name, "confirmed_by_family_on", add_days(nowdate(), -300)
		)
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
