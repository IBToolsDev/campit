# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A form in the web app: who may read and sign it, and what a signature keeps."""

from functools import partial
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_years, now_datetime, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.required_forms import mark_for_correction, receive_on_paper
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.form_page import get_form, submit_form
from campit.forms_page import get_forms
from campit.sealed import SealedError
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_order_races import STRICT, RaceTestCase, run_at_once
from campit.tests.test_orders import make_key
from campit.tests.test_photos import get_picture
from campit.uploads import save_upload

# The answers of last time when there are none that the user may read.
NOTHING = {"is_again": False, "answers": {}, "open": []}


class FormPageTestCase(FormTestCase):
	"""Ben and his sister Lily go to Junior Week, and need a waiver."""

	def setUp(self):
		super().setUp()
		self.session.reload().update({"capacity": 0}).save()
		self.lily = make_person("Lily", 7).name
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": self.lily, "household_role": CHILD})
		household.save()
		self.lilys = self.register(self.lily)
		frappe.local.request_ip = "192.0.2.7"

	def read(self, user: str | None = None, form=None, registration=None) -> dict:
		form, registration = form or self.waiver, registration or self.registration
		return self.call(user or self.parent, get_form, form.name, registration.name)

	def send(self, *registrations, user: str | None = None, form=None, key: str | None = None, **values):
		form = form or self.waiver
		values = {
			"answers": {},
			"send_key": key or make_key(),
			"version": form.version,
			"signer_name": "Anna Smith",
			"agreed": True,
			**values,
		}
		names = [registration.name for registration in registrations or [self.registration]]
		return self.call(user or self.parent, submit_form, form.name, names, **values)

	def assert_refused(self, words: str, *registrations, error=frappe.ValidationError, **values):
		"""Nothing is stored when the web app sends this."""
		before = frappe.db.count("Cmp Form Response")
		frappe.db.savepoint("campit_try")
		with self.assertRaisesRegex(error, words):
			self.send(*registrations, **values)
		frappe.db.rollback(save_point="campit_try")
		self.assertEqual(frappe.db.count("Cmp Form Response"), before)


class TestGetForm(FormPageTestCase):
	def test_a_guardian_reads_the_text_and_the_children_who_need_it(self):
		shown = self.read()
		self.assertEqual(
			[shown[key] for key in ("title", "body", "version", "requires_signature", "questions")],
			["Release Waiver", self.waiver.body, 1, True, []],
		)
		self.assertEqual((shown["note"], shown["answers"]), (None, {}))
		self.assertEqual(
			shown["people"],
			[
				{
					"registration": registration.name,
					"person": registration.attendee,
					"first_name": first_name,
					"photo": None,
					"session_title": "Junior Week",
					"state": "Missing",
				}
				for registration, first_name in ((self.registration, "Ben"), (self.lilys, "Lily"))
			],
		)

	def test_a_plain_form_has_no_text_to_sign(self):
		shown = self.read(form=make_form(needed_for="Every Camper"))
		self.assertEqual(
			(shown["body"], shown["version"], shown["requires_signature"]),
			(None, None, False),
		)

	def test_nobody_else_reads_or_signs_it(self):
		"""In the words for a registration that does not exist, and the lodger is no guardian."""
		for user in (self.neighbor, self.lodger, make_user("Camp Office")):
			with self.subTest(user):
				with self.assertRaisesRegex(frappe.PermissionError, "not in your family"):
					self.read(user)
				self.assertRaises(frappe.PermissionError, self.send, user=user)
		with self.assertRaisesRegex(frappe.PermissionError, "not in your family"):
			self.call(self.parent, get_form, self.waiver.name, "CREG-999999")

	def test_the_other_household_of_a_child_learns_nothing_about_a_camp_week(self):
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		make_household("Reed", {dan: ADULT, self.ben: CHILD})
		self.assertRaises(frappe.PermissionError, self.read, father)
		self.assertRaises(frappe.PermissionError, self.send, user=father)

	def test_only_a_form_that_the_registration_needs_opens(self):
		staff_form = make_form(title="Code of Conduct", needed_for="Every Staff Member")
		off = make_waiver(is_active=0)
		waiting = self.register(self.clara, self.session, override_reason=None)
		frappe.db.set_value("Cmp Registration", waiting.name, "status", "Waitlisted")
		for user, form, registration in (
			(self.parent, staff_form, self.registration),
			(self.parent, off, self.registration),
			(self.neighbor, self.waiver, waiting),
		):
			with self.subTest(form.title), self.assertRaisesRegex(frappe.ValidationError, "does not ask"):
				self.read(user, form, registration)

	def test_an_adult_signs_alone_and_a_child_with_a_login_asks_a_guardian(self):
		sam_login, kim_login = make_user("Camp Family"), make_user("Camp Family")
		sam = make_person("Sam", 19, user=sam_login)
		kim = make_person("Kim", 16, user=kim_login)
		household = frappe.get_doc("Cmp Household", self.home)
		for person in (sam, kim):
			household.append("members", {"member": person.name, "household_role": CHILD})
		household.save()
		sams, kims = self.register(sam.name), self.register(kim.name)

		self.assertEqual([row["first_name"] for row in self.read(sam_login, None, sams)["people"]], ["Sam"])
		self.assertTrue(self.send(sams, user=sam_login, signer_name="Sam Smith"))
		self.assertNotIn("Sam", [row["first_name"] for row in self.read()["people"]])
		self.assertRaises(frappe.PermissionError, self.send, sams)

		with self.assertRaisesRegex(frappe.PermissionError, "ask a parent or guardian"):
			self.read(kim_login, None, kims)
		self.assert_refused("ask a parent", kims, user=kim_login, error=frappe.PermissionError)
		self.assertIn("Kim", [row["first_name"] for row in self.read()["people"]])

	def test_a_correction_starts_from_the_last_answers(self):
		questions = [{"label": "Size", "is_required": 1}, {"label": "Slip", "question_type": "Attach"}]
		form = make_form(questions, needed_for="Every Camper")
		slip = self.call(self.parent, save_upload, get_picture(), "slip.jpg").file_url
		answers = {"size": "Small", "slip": slip}
		[response] = self.send(form=form, answers=answers)
		self.assertEqual(self.read(form=form)["answers"], {})

		mark_for_correction(response, "The slip is too dark.")
		shown = self.read(form=form)
		self.assertEqual((shown["note"], shown["answers"]), ("The slip is too dark.", answers))
		self.assertEqual([row["state"] for row in shown["people"]], ["Needs Correction", "Missing"])

		self.send(form=form, answers={"size": "Medium"})
		self.assertEqual(self.read(form=form)["people"][0]["state"], "Done")


class TestLastAnswers(FormPageTestCase):
	"""Who starts a correction from the answers of someone else. Everyone else reads the note alone."""

	NOTE = "Please say more."

	def setUp(self):
		super().setUp()
		questions = [
			{"label": "Fears", "is_required": 1},
			{"label": "Slip", "question_type": "Attach"},
		]
		self.form = make_form(questions, title="Before You Come", needed_for="Every Camper")
		self.father = make_user("Camp Family")
		self.dan = make_person("Dan", 40, user=self.father).name

	def add_to_household(self, person: str, role: str):
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": person, "household_role": role})
		household.save()

	def send_and_return(self, user: str | None = None, registration=None, **answers):
		"""The family answers, and the office sends it back."""
		answers = {"fears": "The dark", **answers}
		[response] = self.send(
			*([registration] if registration else []), user=user, form=self.form, answers=answers
		)
		mark_for_correction(response, self.NOTE)

	def read_answers(self, user: str | None = None, registration=None) -> dict:
		shown = self.read(user, self.form, registration)
		self.assertEqual(shown["note"], self.NOTE)
		return shown["answers"]

	def test_the_other_guardian_of_the_household_reads_them_without_the_file(self):
		self.add_to_household(self.dan, ADULT)
		slip = self.call(self.parent, save_upload, get_picture(), "slip.jpg").file_url
		self.send_and_return(slip=slip)
		self.assertEqual(self.read_answers(), {"fears": "The dark", "slip": slip})
		self.assertEqual(self.read_answers(self.father), {"fears": "The dark"})

	def test_a_confidential_form_shows_them_to_the_one_who_gave_them(self):
		self.add_to_household(self.dan, ADULT)
		self.form.update({"is_confidential": 1}).save()
		self.send_and_return()
		self.assertEqual(self.read_answers(), {"fears": "The dark"})
		self.assertEqual(self.read_answers(self.father), {})

	def test_the_other_home_of_the_child_reads_none(self):
		"""The form counts for the camp week that the father booked too, so he corrects it."""
		reed = make_household("Reed", {self.dan: ADULT, self.ben: CHILD}).name
		week = make_open_session(title="Canoe Trip", start_date=add_days(nowdate(), 60), end_date=None)
		his = make_registration(week, frappe.get_doc("Cmp Person", self.ben), household=reed, person=self.dan)
		self.send_and_return()
		self.assertEqual(self.read_answers(self.father, his), {})
		self.assertEqual(self.read_answers(), {"fears": "The dark"})

		self.send_and_return(self.father, his, fears="Nothing")
		self.assertEqual(self.read_answers(), {})
		self.assertEqual(self.read_answers(self.father, his), {"fears": "Nothing"})

	def test_who_is_no_guardian_any_more_leaves_none_behind(self):
		self.add_to_household(self.dan, ADULT)
		self.send_and_return(self.father)
		self.assertEqual(self.read_answers(), {"fears": "The dark"})
		restrict(self.ben, self.dan)
		self.assertEqual(self.read_answers(), {})

	def test_the_eighteenth_birthday_closes_what_was_answered_before(self):
		"""Ben sees only what he wrote himself, and his mother nothing of it."""
		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", own)
		self.send_and_return()
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertEqual(self.read_answers(own), {})
		self.assertRaises(frappe.PermissionError, self.read, self.parent, self.form)

		self.send_and_return(own, fears="Heights")
		self.assertEqual(self.read_answers(own), {"fears": "Heights"})
		self.assertRaises(frappe.PermissionError, self.read, self.parent, self.form)
		self.assertNotIn("Heights", frappe.as_json(self.call(self.parent, get_forms)))


class TestDueAgain(FormPageTestCase):
	"""Ben goes to a second camp week, for which the camp asks once more what it asked for the first one."""

	def setUp(self):
		super().setUp()
		questions = [
			{"label": "Size", "question_type": "Select", "options": "Small\nLarge", "is_required": 1},
			{"label": "Fears"},
			{"label": "Can swim", "question_type": "Check"},
			{"label": "Slip", "question_type": "Attach"},
		]
		self.form = make_form(
			questions, title="Before You Come", needed_for="Every Camper", valid_for="Per Session"
		)
		week = make_open_session(title="Canoe Trip", start_date=add_days(nowdate(), 60), end_date=None)
		self.second = self.register(self.ben, week)

	def answer(self, user: str | None = None, registration=None, **answers) -> str:
		answers = {"size": "Small", **answers}
		return self.send(registration or self.registration, user=user, form=self.form, answers=answers)[0]

	def read_again(self, user: str | None = None, registration=None) -> dict:
		shown = self.read(user, self.form, registration or self.second)
		self.assertIsNone(shown["note"])
		return {key: shown[key] for key in ("is_again", "answers", "open")}

	def test_it_opens_with_the_newest_answers_without_the_ticks_and_the_files(self):
		self.assertEqual(self.read_again(), NOTHING)
		slip = self.call(self.parent, save_upload, get_picture(), "slip.jpg").file_url
		self.answer(fears="The dark")
		self.assertEqual(
			self.read_again(),
			{"is_again": True, "answers": {"size": "Small", "fears": "The dark"}, "open": []},
		)
		self.answer(size="Large", can_swim=1, slip=slip)
		self.assertEqual(
			self.read_again(),
			{"is_again": True, "answers": {"size": "Large"}, "open": ["can_swim", "slip"]},
		)
		# Lily never answered it, and for the first camp week it is done.
		self.assertEqual(self.read_again(registration=self.lilys), NOTHING)
		self.assertEqual(self.read_again(registration=self.registration), NOTHING)

	def test_a_form_of_the_season_before_opens_with_them_too(self):
		self.form.reload().update({"valid_for": "Annual"}).save()
		response = self.answer()
		self.assertEqual(self.read_again(), NOTHING)
		frappe.db.set_value("Cmp Form Response", response, "valid_until", add_days(nowdate(), -90))
		self.assertEqual(self.read_again()["answers"], {"size": "Small"})
		self.answer(registration=self.second, size="Large")
		self.assertEqual(self.read_again(), NOTHING)

	def test_an_answer_that_does_not_fit_any_more_stays_empty(self):
		self.answer(fears="The dark")
		self.form.reload()
		self.form.questions[0].options = "Medium\nLarge"
		self.form.questions[1].label = "Favorite game"
		self.form.save()
		self.assertEqual(self.read_again(), {"is_again": True, "answers": {}, "open": ["size", "fears"]})

	def test_a_paper_has_no_answers_and_the_ones_before_it_count(self):
		self.answer()
		week = make_open_session(title="Hiking", start_date=add_days(nowdate(), 90), end_date=None)
		receive_on_paper(self.form.name, self.second.name, nowdate())
		third = self.register(self.ben, week)
		self.assertEqual(self.read_again(registration=third)["answers"], {"size": "Small"})

	def test_the_answers_stay_with_those_who_may_read_them(self):
		"""The other home gets its own ones, even when they are older than those that it may not read."""
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		reed = make_household("Reed", {dan: ADULT, self.ben: CHILD}).name
		child = frappe.get_doc("Cmp Person", self.ben)
		weeks = [
			make_open_session(title="Reed Week", start_date=add_days(nowdate(), days), end_date=None)
			for days in (90, 120)
		]
		his, next_one = (make_registration(week, child, household=reed, person=dan) for week in weeks)
		self.answer(fears="Of his father")
		self.assertEqual(self.read_again(father, his), NOTHING)
		self.answer(father, his, fears="Nothing")
		self.assertEqual(self.read_again(father, next_one)["answers"], {"size": "Small", "fears": "Nothing"})
		self.assertEqual(self.read_again()["answers"], {"size": "Small", "fears": "Of his father"})

	def test_a_confidential_form_and_one_of_a_restricted_guardian_stay_closed(self):
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": dan, "household_role": ADULT})
		household.save()
		self.answer(father)
		self.assertTrue(self.read_again()["is_again"])
		self.form.reload().update({"is_confidential": 1}).save()
		self.assertEqual(self.read_again(), NOTHING)
		self.assertTrue(self.read_again(father)["is_again"])

		self.form.reload().update({"is_confidential": 0}).save()
		restrict(self.ben, dan)
		self.assertEqual(self.read_again(), NOTHING)
		self.assertRaises(frappe.PermissionError, self.read, father, self.form, self.second)

	def test_the_eighteenth_birthday_closes_what_a_parent_wrote(self):
		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", own)
		self.answer()
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertEqual(self.read_again(own), NOTHING)
		self.assertRaises(frappe.PermissionError, self.read, self.parent, self.form, self.second)
		self.answer(own, size="Large")
		self.assertEqual(self.read_again(own)["answers"], {"size": "Large"})

	def test_a_waiver_is_signed_as_it_is_now_and_only_its_questions_are_filled_in(self):
		waiver = make_waiver(title="Ropes Course", questions=[{"label": "Weight"}], valid_for="Per Session")
		self.send(self.registration, form=waiver, answers={"weight": "80"})
		waiver.reload().update({"body": "<p>A new text.</p>"}).save()
		shown = self.read(form=waiver, registration=self.second)
		self.assertEqual((shown["is_again"], shown["answers"]), (True, {"weight": "80"}))
		self.assertEqual((shown["body"], shown["version"]), (waiver.body, 2))
		self.assertNotIn("Anna Smith", frappe.as_json(shown))
		sign = {"form": waiver, "answers": {"weight": "80"}}
		self.assert_refused("text has changed", self.second, version=1, **sign)
		self.assert_refused("full name", self.second, signer_name="", **sign)
		self.assert_refused("I agree", self.second, agreed=False, **sign)
		[response] = self.send(self.second, **sign)
		response = frappe.get_doc("Cmp Form Response", response)
		self.assertEqual((response.agreement_version, response.agreement_text), (2, waiver.body))


class TestSubmitForm(FormPageTestCase):
	def test_one_signature_covers_several_children(self):
		later = self.register_for(add_days(nowdate(), 400), self.lily)
		names = self.send(self.registration, later)
		self.assertEqual(len(names), 2)
		for name, registration in zip(names, (self.registration, later), strict=True):
			response = frappe.get_doc("Cmp Form Response", name)
			self.assertEqual(
				(response.subject, response.registration, response.event, response.person),
				(registration.attendee, registration.name, registration.event, self.anna),
			)
			self.assertEqual(
				(response.signer_name, response.agreed, response.signed_ip, response.agreement_version),
				("Anna Smith", 1, "192.0.2.7", 1),
			)
			self.assertEqual((response.agreement_text, response.status), (self.waiver.body, "Processed"))
			self.assertLess(abs((now_datetime() - response.signed_on).total_seconds()), 60)
		first, second = (frappe.db.get_value("Cmp Form Response", name, "valid_until") for name in names)
		self.assertGreater(second, first)

	def test_a_signature_needs_the_newest_text_the_name_and_the_tick(self):
		self.waiver.reload().update({"body": "<p>A new text.</p>"}).save()
		for values, words in (
			({"version": 1}, "has changed"),
			({"version": None}, "has changed"),
			({"version": 2, "signer_name": "  "}, "full name"),
			({"version": 2, "signer_name": None}, "full name"),
			({"version": 2, "signer_name": "https://example.com"}, "letters"),
			({"version": 2, "agreed": False}, "I agree"),
		):
			with self.subTest(values):
				self.assert_refused(words, **values)
		self.send(version=2)

	def test_a_text_without_a_signature_keeps_what_was_shown(self):
		form = make_waiver(title="Camp Rules", requires_signature=0)
		[name] = self.send(form=form, signer_name="Somebody", agreed=True)
		response = frappe.get_doc("Cmp Form Response", name)
		self.assertEqual((response.agreement_version, response.signer_name, response.agreed), (1, None, 0))

	def test_one_registration_that_does_not_fit_stops_all(self):
		claras = self.register(self.clara)
		self.assert_refused("not in your family", self.registration, claras, error=frappe.PermissionError)
		form = make_form(needed_for="Every Camper", event=self.session.name)
		other = self.register_for(add_days(nowdate(), 90))
		self.assert_refused("does not ask", other, form=form)
		self.assert_refused("does not ask", other, self.registration, form=form)

	def test_a_form_with_questions_is_for_one_at_a_time(self):
		form = make_waiver(questions=[{"label": "Swims", "is_required": 1}])
		answers = {"swims": "Yes"}
		self.assert_refused("one person at a time", self.registration, self.lilys, form=form, answers=answers)
		self.assert_refused("answer this question", form=form)
		self.assertEqual(frappe.local.response.pop("answer_errors")["errors"].keys(), {"swims"})
		self.assert_refused("not a question", form=self.waiver, answers=answers)
		[name] = self.send(form=form, answers=answers)
		response = frappe.get_doc("Cmp Form Response", name)
		self.assertEqual((response.answers[0].answer, response.status), ("Yes", "New"))

	def test_an_error_keeps_no_answer(self):
		form = make_form(needed_for="Every Camper", is_confidential=1)
		mistake = patch("campit.form_page.add_response", side_effect=KeyError("Lives with an aunt"))
		with mistake, patch.object(frappe, "logger"), self.assertRaises(SealedError) as caught:
			self.send(form=form, answers={"swims": "Yes"})
		self.assertTrue(caught.exception.skip_error_log)
		self.assertNotIn("aunt", str(caught.exception) + frappe.get_traceback())

	def test_the_same_key_makes_nothing_new(self):
		key = make_key()
		first = self.send(self.registration, key=key)
		self.assertEqual(self.send(self.registration, key=key), first)
		# What the first try did not have is still made, and the text can change between the two.
		both = self.send(self.registration, self.lilys, key=key)
		self.assertEqual((both[0], len(set(both))), (first[0], 2))
		self.waiver.reload().update({"body": "<p>A new text.</p>"}).save()
		self.assertEqual(self.send(self.registration, self.lilys, key=key, version=1), both)

		# Two forms of one request share a key.
		self.send(self.registration, key=key, form=make_waiver(title="Medical Consent"))
		claras = self.register(self.clara)
		self.assert_refused("cannot be read", claras, user=self.neighbor, key=key, version=2)
		self.assert_refused("cannot be read", key="short")

	def test_a_paper_leaves_nothing_to_sign(self):
		receive_on_paper(self.waiver.name, self.registration.name, nowdate())
		self.assertEqual([row["state"] for row in self.read()["people"]], ["Done", "Missing"])


class TestTwoTaps(RaceTestCase):
	def test_two_taps_make_one_signature(self):
		modes = (False, True) if frappe.db.sql("show variables like %s", STRICT) else (False,)
		for is_strict in modes:
			with self.subTest(is_strict=is_strict):
				user, children = self.make_family("Anna", "Ben")
				week, waiver = self.make_session(), make_waiver()
				self.addCleanup(self.delete_waiver, waiver.name)
				names = [make_registration(week, child).name for child in children]
				frappe.db.commit()

				def sign(send_key: str, user=user, waiver=waiver.name, names=names) -> list[str]:
					frappe.set_user(user)
					return submit_form(waiver, names, {}, send_key, 1, "Ruth Smith", True)

				key = make_key()
				taps = [partial(sign, key)] * 3
				first, second, third, other = run_at_once(
					*taps, partial(sign, make_key()), is_strict=is_strict
				)
				frappe.db.rollback()
				self.assertEqual((second, third), (first, first))
				self.assertEqual(len({*first, *other}), 4)
				self.assertEqual(frappe.db.count("Cmp Form Response", {"question_set": waiver.name}), 4)

	def delete_waiver(self, name: str):
		frappe.db.delete("Cmp Form Response", {"question_set": name})
		delete_documents("Cmp Question Set", {"name": name})
		frappe.db.commit()
