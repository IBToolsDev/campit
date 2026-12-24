# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import ast
import json
import shutil
import subprocess

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.questions import check_answers, get_questions, get_shown
from campit.tests.people import make_user
from campit.tests.shipped import APP_DIR, AppSource, get_app_source, get_call_name

FRONTEND = APP_DIR.parent / "frontend"
QUESTIONS = [
	{"label": "Nickname", "question_type": "Data"},
	{"label": "Anything else?", "question_type": "Small Text"},
	{"label": "Shirt", "question_type": "Select", "options": "Small\nMedium"},
	{"label": "Needs a ride", "question_type": "Check"},
	{
		"label": "Pickup place",
		"is_required": 1,
		"depends_on_field": "Needs a ride",
		"depends_on_value": "yes",
	},
	{"label": "Arrives on", "question_type": "Date"},
	{"label": "Nights", "question_type": "Int"},
	{"label": "Other email", "question_type": "Email"},
	{"label": "Other phone", "question_type": "Phone"},
	{"label": "Permission slip", "question_type": "Attach"},
	{"label": "Activities", "question_type": "Multi Select", "options": "Canoe\nArchery"},
	{"label": "Arrives at", "question_type": "Time"},
]
# Cmp Answer is in several doctypes, so a query without this reads or deletes the others' rows too.
QUERIES = ("get_all", "get_list", "get_value", "get_values", "exists", "count", "delete", "set_value")


def make_form(questions=QUESTIONS, **values):
	form = {"doctype": "Cmp Question Set", "title": "Test Questions", "questions": questions, **values}
	return frappe.get_doc(form).insert()


def make_response(form, **answers):
	rows = [{"question": name, "answer": answer} for name, answer in answers.items()]
	response = {"doctype": "Cmp Form Response", "question_set": form.name, "answers": rows}
	return frappe.get_doc(response).insert()


def get_unfiltered_queries(source: AppSource) -> list[str]:
	found = []
	for module, tree in source.trees.items():
		for node in ast.walk(tree):
			if (
				isinstance(node, ast.Call)
				and get_call_name(node) in QUERIES
				and any(isinstance(arg, ast.Constant) and arg.value == "Cmp Answer" for arg in node.args)
				and "parenttype" not in ast.unparse(node)
			):
				found.append(f"{module}:{node.lineno}")
	return found


class QuestionTestCase(IntegrationTestCase):
	def tearDown(self):
		frappe.local.response.pop("answer_errors", None)
		frappe.clear_messages()
		super().tearDown()

	def make_file(self, user: str, is_private: int = 1) -> str:
		"""The address of a new file that *user* uploaded."""
		content = frappe.generate_hash()
		file = {
			"doctype": "File",
			"file_name": f"{content}.txt",
			"content": content,
			"is_private": is_private,
		}
		with self.set_user(user):
			return frappe.get_doc(file).insert(ignore_permissions=True).file_url

	def get_refused(self, form, answers: dict) -> list[str]:
		"""The answer names that `check_answers` refuses in *answers*."""
		frappe.local.response.pop("answer_errors", None)
		with self.assertRaises(frappe.ValidationError):
			check_answers(form.name, answers)
		return sorted(frappe.local.response["answer_errors"]["errors"])


class TestSharedCases(QuestionTestCase):
	"""The cases that the web app's rule passes too (frontend/checks/forms.ts)."""

	def test_the_server_asks_and_requires_what_the_cases_say(self):
		shared = json.loads((FRONTEND / "src/forms/cases.json").read_text())
		form = make_form(
			[{**row, "options": "\n".join(row.get("options", []))} for row in shared["questions"]]
		)

		for case in shared["cases"]:
			with self.subTest(case["name"]):
				shown = [question.fieldname for question in get_shown(form.questions, case["answers"])]
				self.assertEqual(shown, case["shown"])
				if case["missing"]:
					self.assertEqual(self.get_refused(form, case["answers"]), sorted(case["missing"]))
				else:
					check_answers(form.name, case["answers"])

	def test_the_web_app_passes_the_cases(self):
		node = shutil.which("node")
		if not node:
			self.skipTest("Node is not installed")
		run = subprocess.run([node, FRONTEND / "checks/forms.ts"], capture_output=True, text=True)
		self.assertEqual(run.returncode, 0, run.stderr)


class TestCheckAnswers(QuestionTestCase):
	def setUp(self):
		super().setUp()
		self.form = make_form()

	def test_answers_are_kept_as_text_with_the_question_as_asked(self):
		rows = check_answers(
			self.form.name,
			{
				"nickname": " Ann ",
				"anything_else": " ",
				"shirt": "Medium",
				"needs_a_ride": True,
				"pickup_place": "Church",
				"arrives_on": "2027-07-05",
				"nights": 2,
				"activities": ["Archery", "Canoe", "Archery"],
				"arrives_at": "9:30:00",
			},
			attendee="CPER-0001",
		)

		self.assertEqual(
			{row["question"]: row["answer"] for row in rows},
			{
				"nickname": "Ann",
				"shirt": "Medium",
				"needs_a_ride": "Yes",
				"pickup_place": "Church",
				"arrives_on": "2027-07-05",
				"nights": "2",
				"activities": "Archery\nCanoe",
				"arrives_at": "09:30",
			},
		)
		self.assertEqual((rows[0]["label"], rows[0]["attendee"]), ("Nickname", "CPER-0001"))

	def test_an_unticked_box_is_kept_as_no(self):
		rows = check_answers(self.form.name, {})

		self.assertEqual([(row["question"], row["answer"]) for row in rows], [("needs_a_ride", "No")])

	def test_an_answer_that_does_not_fit_its_question_is_refused(self):
		for name, answer in (
			("nickname", {"a": 1}),
			("shirt", "Huge"),
			("shirt", ["Small"]),
			("activities", ["Canoe", "Golf"]),
			("arrives_on", "07/05/2027"),
			("arrives_on", "2027-02-30"),
			("nights", "two"),
			("other_email", "not an address"),
			("other_phone", "call me"),
			("arrives_at", "25:00"),
			("permission_slip", "/private/files/none.pdf"),
		):
			with self.subTest(name=name, answer=answer):
				self.assertEqual(self.get_refused(self.form, {name: answer}), [name])

	def test_an_answer_to_a_hidden_or_unknown_question_is_refused(self):
		answers = {"pickup_place": "Church", "allergies": "Peanuts"}

		self.assertEqual(self.get_refused(self.form, answers), ["allergies", "pickup_place"])

	def test_the_message_does_not_run_what_was_typed(self):
		with self.assertRaises(frappe.ValidationError) as refused:
			check_answers(self.form.name, {"<img src=x>": "1"})

		self.assertNotIn("<img", str(refused.exception))

	def test_a_file_must_be_a_private_file_of_the_user_who_answers(self):
		family, other = make_user("Camp Family"), make_user("Camp Family")
		own, theirs, public = (
			self.make_file(family),
			self.make_file(other),
			self.make_file(family, is_private=0),
		)

		with self.set_user(family):
			for file_url in (theirs, public):
				self.assertEqual(
					self.get_refused(self.form, {"permission_slip": file_url}), ["permission_slip"]
				)
			check_answers(self.form.name, {"permission_slip": own})

		guest_file = self.make_file("Guest")
		with self.set_user("Guest"):
			self.assertEqual(
				self.get_refused(self.form, {"permission_slip": guest_file}), ["permission_slip"]
			)

	def test_the_app_gets_the_questions_with_their_choices_and_conditions(self):
		questions = {row["fieldname"]: row for row in get_questions(self.form.name)["questions"]}

		self.assertEqual(questions["shirt"]["options"], ["Small", "Medium"])
		self.assertEqual(
			(questions["pickup_place"]["depends_on_field"], questions["pickup_place"]["depends_on_value"]),
			("needs_a_ride", "Yes"),
		)


class TestQuestionSet(QuestionTestCase):
	def test_two_questions_with_the_same_label_keep_their_own_answers(self):
		form = make_form([{"label": "Which ones?"}, {"label": "Which ones?"}, {"label": "Which ones_2"}])
		names = [row.fieldname for row in form.questions]

		self.assertEqual(len(set(names)), 3)
		rows = check_answers(form.name, dict(zip(names, ["a", "b", "c"], strict=True)))
		self.assertEqual([row["answer"] for row in rows], ["a", "b", "c"])

	def test_a_form_that_cannot_work_is_refused(self):
		tick = {"label": "Ride", "question_type": "Check"}
		then = {"label": "From where?", "depends_on_field": "ride", "depends_on_value": "Yes"}
		for name, questions in (
			("a repeated answer name", [{"label": "A", "fieldname": "x"}, {"label": "B", "fieldname": "x"}]),
			("no choices", [{"label": "Size", "question_type": "Select"}]),
			("a later question", [then, tick]),
			("a line of text", [{"label": "Ride"}, then]),
			("another value", [tick, {**then, "depends_on_value": "Maybe"}]),
			(
				"a chain",
				[
					tick,
					{**tick, "label": "Van", "depends_on_field": "ride", "depends_on_value": "Yes"},
					{**then, "depends_on_field": "van"},
				],
			),
			("two that read the same", [tick, tick, {**then, "depends_on_field": "Ride?"}]),
		):
			with self.subTest(name), self.assertRaises(frappe.ValidationError):
				make_form(questions)


class TestFormResponse(QuestionTestCase):
	def test_a_later_change_to_the_form_leaves_old_answers_readable(self):
		form = make_form([{"label": "Shirt", "question_type": "Select", "options": "Small\nMedium"}])
		response = make_response(form, shirt="Small")

		form.questions[0].label = "T-shirt size"
		form.questions[0].options = "Medium\nLarge"
		form.save()
		response.reload()
		response.status = "Processed"
		response.save()

		self.assertEqual((response.answers[0].label, response.answers[0].answer), ("Shirt", "Small"))
		self.assertEqual(self.get_refused(form, {"shirt": "Small"}), ["shirt"])

	def test_a_response_checks_its_answers_and_takes_the_name(self):
		form = make_form()
		response = frappe.get_doc(
			{
				"doctype": "Cmp Form Response",
				"question_set": form.name,
				"first_name": "Ruth",
				"last_name": "Testfamily",
				"answers": [{"question": "shirt", "answer": "Small", "label": "Made up"}],
			}
		).insert()

		self.assertEqual(response.full_name, "Ruth Testfamily")
		self.assertEqual(response.answers[0].label, "Shirt")
		with self.assertRaises(frappe.ValidationError):
			make_response(form, shirt="Huge")

	def test_a_form_that_is_not_in_use_takes_no_response(self):
		form = make_form(is_active=0)

		with self.assertRaises(frappe.ValidationError):
			make_response(form)

	def test_the_office_can_open_an_attached_file_and_another_family_cannot(self):
		form = make_form([{"label": "Slip", "question_type": "Attach"}])
		family, other = make_user("Camp Family"), make_user("Camp Family")
		office = make_user("Camp Office")
		file_url = self.make_file(family)

		with self.set_user(family):
			rows = check_answers(form.name, {"slip": file_url})
			response = insert_as_camp(form, rows)

		file = frappe.get_doc("File", {"file_url": file_url})
		self.assertEqual(file.attached_to_name, response.name)
		self.assertTrue(file.has_permission("read", user=office))
		self.assertFalse(file.has_permission("read", user=other))

		# A second response with the same file gets its own attachment.
		with self.set_user(family):
			second = insert_as_camp(form, rows)
		filters = {"file_url": file_url, "attached_to_name": second.name}
		self.assertTrue(frappe.db.exists("File", filters))


def insert_as_camp(form, rows: list[dict]):
	"""A response as Campit's own methods save one for a family, which has no permission row."""
	response = {"doctype": "Cmp Form Response", "question_set": form.name, "answers": rows}
	return frappe.get_doc(response).insert(ignore_permissions=True)


class TestAnswerQueries(IntegrationTestCase):
	def test_every_query_on_answers_names_the_parent_doctype(self):
		self.assertEqual(get_unfiltered_queries(get_app_source()), [])

	def test_a_query_without_it_is_found(self):
		source = AppSource(
			{
				"campit.a": 'frappe.get_all("Cmp Answer", filters={"parent": name})',
				"campit.b": 'frappe.db.delete("Cmp Answer", {"parenttype": doctype, "parent": name})',
			}
		)
		self.assertEqual(get_unfiltered_queries(source), ["campit.a:1"])
