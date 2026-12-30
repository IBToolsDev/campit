# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Orders of the web app: all lines or none, only the family's own people, and one result for each key."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_years, nowdate

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.seats import ATTEMPTS
from campit.cmp_camp.test_questions import make_form
from campit.orders import MOST_LINES, make_order, place_order, retry_when_busy
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_navigation import set_payment_mode

CARE = {"item": "Before Care", "is_limited": 1, "quantity_needed": 1}


def make_key() -> str:
	return frappe.generate_hash(length=32)


def make_line(attendee, session, selection: str | None = "Camper", **values) -> dict:
	return {"attendee": attendee.name, "session": session.name, "selection": selection, **values}


class OrderTestCase(RegistrationTestCase):
	def setUp(self):
		self.user = make_user("Camp Family")
		self.mother = make_person("Ruth", 40, user=self.user, primary_email="ruth@example.com")
		self.anna, self.ben = make_person("Anna", 10), make_person("Ben", 8)
		roles = {self.mother.name: "Adult", self.anna.name: "Child", self.ben.name: "Child"}
		self.household = make_household("Testfamily", roles, primary_contact=self.mother.name)
		self.enqueue = self.enterContext(patch.object(frappe, "enqueue"))

	def tearDown(self):
		frappe.local.response.pop("order_errors", None)
		super().tearDown()

	def make_session(self, first: int = 30, **values):
		days = {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), first + 5)}
		return make_open_session(**days, **values)

	def order(self, *lines: dict, key: str | None = None, user: str | None = None, **cart) -> dict:
		with self.set_user(user or self.user):
			return place_order({"lines": list(lines), **cart}, key or make_key())

	def assert_refused(self, *lines: dict, **values) -> list[dict]:
		"""The errors of an order of *lines*, which stores nothing and sends nothing."""
		before = frappe.get_all("Cmp Registration", pluck="name")
		frappe.clear_messages()
		self.enqueue.reset_mock()
		self.assertRaises(frappe.ValidationError, self.order, *lines, **values)
		self.assertEqual(frappe.get_all("Cmp Registration", pluck="name"), before)
		self.assertEqual(len(frappe.get_message_log()), 1)
		self.enqueue.assert_not_called()
		return frappe.local.response.pop("order_errors", [])


class TestPlaceOrder(OrderTestCase):
	def test_two_children_in_two_sessions_make_four_registrations(self):
		# A free camp's answer has no word about money.
		set_payment_mode("Free")
		first, second = self.make_session(30, title="Junior Week"), self.make_session(40)
		key = make_key()
		order = self.order(
			*(make_line(child, session) for session in (first, second) for child in (self.anna, self.ben)),
			key=key,
		)

		self.assertEqual(set(order), {"order_key", "registrations"})
		rows = order["registrations"]
		self.assertEqual(order["order_key"], key)
		self.assertEqual([row["attendee_name"] for row in rows], ["Anna Testfamily", "Ben Testfamily"] * 2)
		name = rows[0].pop("name")
		self.assertEqual(
			rows[0],
			{
				"attendee": self.anna.name,
				"attendee_name": "Anna Testfamily",
				"session": first.name,
				"session_title": "Junior Week",
				"start_date": add_days(nowdate(), 30),
				"end_date": add_days(nowdate(), 35),
				"selection": "Camper",
				"status": "Confirmed",
			},
		)
		stored = frappe.get_doc("Cmp Registration", name)
		self.assertEqual(
			(stored.person, stored.household, stored.source, stored.order_key),
			(self.mother.name, self.household.name, "Camp App", key),
		)
		self.enqueue.assert_called_once_with(
			"campit.cmp_camp.sending.send_order", order_key=key, enqueue_after_commit=True
		)

	def test_the_same_key_returns_the_first_order(self):
		session, other = self.make_session(30), self.make_session(40)
		key = make_key()
		first = self.order(make_line(self.anna, session), key=key)
		self.enqueue.reset_mock()

		self.assertEqual(self.order(make_line(self.anna, session), key=key), first)
		self.assertEqual(self.order(make_line(self.ben, other), key=key), first)
		# Registration can close between the first try and the second.
		session.reload().update({"publish": 0})
		session.save()
		self.assertEqual(self.order(make_line(self.anna, session), key=key), first)
		self.assertEqual(frappe.db.count("Cmp Registration", {"order_key": key}), 1)
		self.enqueue.assert_not_called()

	def test_the_key_of_another_family_shows_nothing(self):
		key = make_key()
		session = self.make_session()
		self.order(make_line(self.anna, session), key=key)
		stranger = make_user("Camp Family")
		peter = make_person("Peter", 40, user=stranger)
		self.assert_refused(make_line(peter, self.make_session(40)), key=key, user=stranger)

	def test_a_full_camp_week_waits_and_the_other_line_is_confirmed(self):
		full, open_session = self.make_session(30, capacity=1), self.make_session(40)
		make_registration(full, make_person("Carl", 9))
		order = self.order(make_line(self.anna, full), make_line(self.anna, open_session))
		self.assertEqual([row["status"] for row in order["registrations"]], ["Waitlisted", "Confirmed"])

	def test_the_last_place_goes_to_the_first_line(self):
		session = self.make_session(capacity=1)
		order = self.order(make_line(self.anna, session), make_line(self.ben, session))
		self.assertEqual([row["status"] for row in order["registrations"]], ["Confirmed", "Waitlisted"])

	def test_one_refused_line_stores_nothing_and_each_problem_is_told(self):
		teens, children = self.make_session(30, min_age=13), self.make_session(40, items=[CARE])
		errors = self.assert_refused(
			make_line(self.anna, teens),
			make_line(self.anna, children, items={"Before Care": 1}),
			make_line(self.ben, children, items={"Before Care": 1}),
			make_line(self.ben, children),
		)
		self.assertEqual(
			errors,
			[
				{
					"line": 0,
					"message": "Anna will be 10 years old on the first day, and this camp week is for ages 13 and older.",
					"answers": {},
				},
				{"line": 2, "message": "There is no more room for Before Care.", "answers": {}},
			],
		)

	def test_a_missing_answer_names_its_question(self):
		questions = [
			{"label": "Shirt Size", "question_type": "Select", "options": "Small\nLarge", "is_required": 1},
			{"label": "Activities", "question_type": "Multi Select", "options": "Swimming\nCrafts"},
		]
		session = self.make_session(question_set=make_form(questions).name)
		answers = {"shirt_size": "Small", "activities": ["Swimming", "Crafts"]}
		errors = self.assert_refused(
			make_line(self.anna, session, answers=answers),
			make_line(self.ben, session, answers={"shirt_size": "Huge"}),
			make_line(self.ben, session),
		)
		self.assertEqual([error["line"] for error in errors], [1, 2])
		self.assertEqual(errors[0]["answers"], {"shirt_size": "This is not one of the choices."})
		self.assertEqual(errors[1]["message"], "Shirt Size: Please answer this question.")
		self.assertNotIn("answer_errors", frappe.local.response)

		order = self.order(make_line(self.anna, session, answers=answers))
		stored = frappe.get_doc("Cmp Registration", order["registrations"][0]["name"])
		self.assertEqual([row.answer for row in stored.answers], ["Small", "Swimming\nCrafts"])

	def test_a_file_that_the_family_added_belongs_to_its_registration(self):
		form = make_form([{"label": "Doctor's Note", "question_type": "Attach"}])
		session = self.make_session(question_set=form.name)
		file = {"doctype": "File", "file_name": "note.txt", "content": make_key(), "is_private": 1}
		with self.set_user(self.user):
			own = frappe.get_doc(file).insert(ignore_permissions=True)
		other = frappe.get_doc({**file, "content": make_key()}).insert()
		question = form.questions[0].fieldname

		self.assert_refused(make_line(self.anna, session, answers={question: other.file_url}))
		order = self.order(make_line(self.anna, session, answers={question: own.file_url}))
		name = order["registrations"][0]["name"]
		self.assertTrue(frappe.db.exists("File", {"file_url": own.file_url, "attached_to_name": name}))

	def test_a_name_with_signs_reads_as_plain_text(self):
		child = make_person("<b>D'Arcy</b> & Co", 10)
		self.household.reload().append("members", {"member": child.name, "household_role": "Child"})
		self.household.save()
		[error] = self.assert_refused(make_line(child, self.make_session(min_age=13)))
		self.assertTrue(error["message"].startswith(f"{child.first_name} will be 10 years old"), error)


class TestWhoMayOrder(OrderTestCase):
	def test_a_child_of_another_family_is_as_unknown_as_no_child(self):
		session, other_child = self.make_session(), make_person("Carl", 9)
		make_household("Otherfamily", {make_person("Peter", 41).name: "Adult", other_child.name: "Child"})
		messages = {
			self.assert_refused({**make_line(self.anna, session), "attendee": attendee})[0]["message"]
			for attendee in (other_child.name, "CPER-9999", None)
		}
		self.assertEqual(messages, {"This person is not in your family."})

	def test_only_a_guardian_registers_a_child(self):
		user = make_user("Camp Family")
		aunt = make_person("Lois", 35, user=user)
		self.household.reload().append("members", {"member": aunt.name, "household_role": "Other Adult"})
		self.household.save()
		session = self.make_session()

		self.assert_refused(make_line(self.anna, session), user=user)
		order = self.order(make_line(aunt, session), user=user)
		self.assertEqual(order["registrations"][0]["attendee"], aunt.name)

	def test_a_pupil_of_eighteen_registers_and_so_does_a_parent(self):
		user = make_user("Camp Family")
		self.anna.reload().update({"user": user, "birth_date": add_years(nowdate(), -18)})
		self.anna.save()
		self.order(make_line(self.anna, self.make_session(30)))
		order = self.order(make_line(self.anna, self.make_session(60)), user=user)
		stored = frappe.get_doc("Cmp Registration", order["registrations"][0]["name"])
		self.assertEqual((stored.person, stored.household), (self.anna.name, self.household.name))
		self.assert_refused(make_line(self.ben, self.make_session(90)), user=user)

	def test_a_child_with_a_login_asks_a_parent(self):
		user = make_user("Camp Family")
		self.anna.reload().update({"user": user})
		self.anna.save()
		self.assertEqual(self.assert_refused(make_line(self.anna, self.make_session()), user=user), [])

	def test_a_user_whom_the_camp_does_not_know_orders_nothing(self):
		self.assert_refused(make_line(self.anna, self.make_session()), user=make_user("Camp Family"))

	def test_a_hidden_camp_week_is_as_closed_as_none(self):
		hidden = self.make_session(publish=0, selections=[{"selection": "Secret"}])
		messages = {
			self.assert_refused({**make_line(self.anna, hidden, selection=None), "session": session})[0][
				"message"
			]
			for session in (hidden.name, "CSES-9999", None)
		}
		self.assertEqual(messages, {"This camp week is not open for registration."})

	def test_a_line_without_a_camp_week_is_refused_beside_a_good_one(self):
		good = make_line(self.anna, self.make_session())
		for line in ({"attendee": self.ben.name}, {"session": good["session"]}):
			with self.subTest(line):
				self.assertEqual([error["line"] for error in self.assert_refused(line, good)], [0])

	def test_a_cart_decides_only_what_a_family_may_choose(self):
		session = self.make_session(sign_up_requires_approval=1)
		sent = {
			"status": "Confirmed",
			"approved_by": self.user,
			"override_reason": "Please",
			"source": DESK,
			"person": self.anna.name,
			"household": None,
			"amount_due": -5,
			"notes": "For the office",
			"doctype": "Cmp Person",
		}
		order = self.order(make_line(self.anna, session, **sent), **sent)
		stored = frappe.get_doc("Cmp Registration", order["registrations"][0]["name"])
		self.assertEqual((stored.status, stored.source), ("Pending", "Camp App"))
		self.assertEqual((stored.person, stored.household), (self.mother.name, self.household.name))
		for fieldname in ("approved_by", "override_reason", "amount_due", "notes"):
			self.assertFalse(stored.get(fieldname), fieldname)

	def test_an_unreadable_cart_is_refused(self):
		line = make_line(self.anna, self.make_session(items=[CARE]))
		for cart in (
			"{",
			"[]",
			"null",
			json.dumps({"lines": []}),
			json.dumps({"lines": [line] * (MOST_LINES + 1)}),
			json.dumps({"lines": ["Anna"]}),
			json.dumps({"lines": [{**line, "attendee": ["!=", ""]}]}),
			json.dumps({"lines": [{**line, "answers": ["Small"]}]}),
			json.dumps({"lines": [{**line, "items": {"Before Care": -1}}]}),
			json.dumps({"lines": [{**line, "items": {"Before Care": "1"}}]}),
		):
			with self.subTest(cart=cart[:80]), self.set_user(self.user):
				self.assertRaises(frappe.ValidationError, place_order, cart, make_key())
		for key in ("", "short", "x" * 65, "' or 1 = 1 or name = '"):
			with self.subTest(key=key), self.set_user(self.user):
				self.assertRaises(frappe.ValidationError, place_order, {"lines": [line]}, key)
		self.assertEqual(
			self.order({**line, "items": {"Before Care": 0}})["registrations"][0]["status"], "Confirmed"
		)


class TestMakeOrder(OrderTestCase):
	def test_the_office_lets_someone_in_with_a_reason(self):
		session = self.make_session(publish=0, capacity=1, max_age=9)
		cart = {"lines": [make_line(self.anna, session), make_line(self.ben, session)]}
		arguments = (cart, make_key(), DESK, self.mother.name, self.household.name)
		self.assertRaises(frappe.ValidationError, make_order, *arguments)

		order = make_order(*arguments, override_reason="The director said yes")
		self.assertEqual([row["status"] for row in order["registrations"]], ["Confirmed", "Confirmed"])
		stored = frappe.get_doc("Cmp Registration", order["registrations"][0]["name"])
		self.assertEqual((stored.source, stored.overridden_by), (DESK, "Administrator"))


class TestRetry(OrderTestCase):
	def test_a_stopped_request_runs_again(self):
		for error, runs in ((frappe.QueryDeadlockError, ATTEMPTS), (frappe.QueryTimeoutError, 1)):
			calls = []

			@retry_when_busy
			def always_busy(error=error, calls=calls):
				calls.append(1)
				raise error

			with self.subTest(error=error.__name__), patch.object(frappe.db, "rollback") as rollback:
				with self.assertRaises(frappe.ValidationError) as refusal:
					always_busy()
				# The gate and the nurse read it too.
				self.assertEqual(
					str(refusal.exception), "Campit is very busy right now. Please try again in a minute."
				)
				self.assertEqual((len(calls), rollback.call_count), (runs, runs))

	def test_only_the_outer_one_of_two_starts_over(self):
		"""What the outer one did before must not be lost while the inner one goes on."""
		calls = []

		@retry_when_busy
		def approve_one():
			calls.append("one")
			if calls.count("one") == 1:
				raise frappe.QueryDeadlockError

		@retry_when_busy
		def approve_all():
			calls.append("all")
			approve_one()

		with patch.object(frappe.db, "rollback"):
			approve_all()
			self.assertEqual(calls, ["all", "one", "all", "one"])
			self.assertRaises(frappe.ValidationError, self.raise_always)
			# Each of them starts over by itself again.
			calls.clear()
			approve_one()
			self.assertEqual(calls, ["one", "one"])

	@staticmethod
	@retry_when_busy
	def raise_always():
		raise frappe.QueryDeadlockError

	def test_the_save_of_a_form_says_so_and_code_hears_the_error(self):
		for doctype in ("Cmp Registration", "Cmp Payment", "Cmp Household", "Cmp Person", "Cmp Session"):
			document = frappe.new_doc(doctype)
			with (
				self.subTest(doctype=doctype),
				patch("frappe.model.document.Document.save", side_effect=frappe.QueryDeadlockError),
			):
				with self.assertRaisesRegex(frappe.ValidationError, "Please try again"):
					document.save()
				document.flags.set_by_code = True
				self.assertRaises(frappe.QueryDeadlockError, document.save)
