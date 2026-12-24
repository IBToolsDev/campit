# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The questions of a form, which of them show, and whether the answers fit.

A Question Set lists the questions. A question can have one condition: it is asked only when an earlier
question that is always asked has a certain answer. The server decides with `check_answers`. The web app
mirrors the rule in frontend/src/forms/rule.ts, and both pass the cases in frontend/src/forms/cases.json.

An answer is kept as text in a Cmp Answer row, with the question as it was asked, so a later change to the
form does not change an old answer: a tick as Yes or No, a date as YYYY-MM-DD, a time as HH:MM, several
choices one on each line, and a file as its private address. A question left blank keeps no row. A query on
Cmp Answer filters by parenttype, because several doctypes hold the table.
"""

import re
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, escape_html, validate_email_address, validate_phone_number

YES, NO = "Yes", "No"
CHOICE_TYPES = ("Select", "Multi Select")
# The types with a known set of answers, which another question can depend on.
CONDITION_TYPES = (*CHOICE_TYPES, "Check")
# What can have files in its answers.
ANSWERED = ("Cmp Form Response", "Cmp Registration")
TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(:[0-5]\d)?")


def get_fieldname(text: str | None) -> str:
	"""*text* as an answer name: lower case, with each run of anything but letters and digits made one "_"."""
	return re.sub(r"\W+", "_", cstr(text).lower()).strip("_")


def get_choices(options: str | None) -> list[str]:
	"""The choices of a question, one on each line of *options*."""
	return list(dict.fromkeys(line.strip() for line in cstr(options).splitlines() if line.strip()))


def get_values(question, answer) -> list[str]:
	"""What *answer* holds for *question*: Yes or No for a tick, each choice of a Multi Select, else the text."""
	if question.question_type == "Check":
		return [YES if cstr(answer).strip().lower() in ("1", "true", "yes") else NO]
	if question.question_type == "Multi Select":
		items = answer if isinstance(answer, list) else cstr(answer).splitlines()
	else:
		items = [answer]
	return [text for item in items if (text := cstr(item).strip())]


def is_blank(question, answer) -> bool:
	"""True when *answer* is no answer. A tick that is not ticked is none."""
	return get_values(question, answer) in ([], [NO] if question.question_type == "Check" else [])


def get_shown(questions: list, answers: dict) -> list:
	"""The questions of *questions* that are asked when *answers* are given."""
	by_name = {question.fieldname: question for question in questions}
	shown = []
	for question in questions:
		source = by_name.get(question.depends_on_field)
		if not question.depends_on_field or (
			source and question.depends_on_value in get_values(source, answers.get(source.fieldname))
		):
			shown.append(question)
	return shown


def get_questions(question_set: str) -> dict:
	"""The form *question_set* as the web app gets it. The caller checks that the reader may use it."""
	form = frappe.get_cached_doc("Cmp Question Set", question_set)
	fields = ("fieldname", "label", "question_type", "help_text", "depends_on_field", "depends_on_value")
	questions = [
		{
			**{field: row.get(field) for field in fields},
			"is_required": bool(row.is_required),
			"options": get_choices(row.options) if row.question_type in CHOICE_TYPES else [],
		}
		for row in form.questions
	]
	return {"name": form.name, "title": form.title, "description": form.description, "questions": questions}


def check_answers(question_set: str, answers: dict, attendee: str | None = None) -> list[dict]:
	"""The Cmp Answer rows for *answers*, {answer name: answer}, to the form *question_set*.

	Refuses a required question left blank, an answer that does not fit its question, and an answer to a
	question that is not asked. `frappe.local.response["answer_errors"]` then names each such question for the
	web app. An Attach answer must be a private file of the signed-in user.
	"""
	questions = frappe.get_cached_doc("Cmp Question Set", question_set).questions
	shown = {question.fieldname for question in get_shown(questions, answers)}
	rows, errors, labels = [], {}, {}
	for question in questions:
		name = question.fieldname
		labels[name] = question.label
		answer = answers.get(name)
		if name not in shown:
			if not is_blank(question, answer):
				errors[name] = _("This question is not asked with these answers.")
			continue
		if is_blank(question, answer):
			if question.is_required:
				errors[name] = _("Please answer this question.")
			# An unticked box is an answer too.
			if question.question_type != "Check":
				continue
		text, error = read_answer(question, answer)
		if error:
			errors[name] = error
		rows.append({"question": name, "label": question.label, "answer": text, "attendee": attendee})
	for name in answers.keys() - labels.keys():
		errors[name] = _("This is not a question of this form.")

	if errors:
		refuse_answers(errors, labels, attendee)
	return rows


def read_answer(question, answer) -> tuple[str, str | None]:
	"""*answer* as the text kept for *question*, and why it does not fit, or None."""
	several = question.question_type == "Multi Select"
	if isinstance(answer, dict) or (isinstance(answer, list) and not several):
		return "", _("This answer cannot be read.")

	values = get_values(question, answer)
	if several:
		values = list(dict.fromkeys(values))
	text = "\n".join(values)
	kind = question.question_type
	if kind in CHOICE_TYPES and not set(values) <= set(get_choices(question.options)):
		return text, _("This is not one of the choices.")
	if kind == "Int" and not re.fullmatch(r"-?\d{1,15}", text):
		return text, _("Please enter a whole number.")
	if kind == "Email" and not validate_email_address(text):
		return text, _("Please enter an email address.")
	if kind == "Phone" and not validate_phone_number(text):
		return text, _("Please enter a phone number.")
	if kind == "Date" and not is_date(text):
		return text, _("Please enter a date.")
	if kind == "Time":
		time = TIME.fullmatch(text)
		return (f"{int(time[1]):02}:{time[2]}", None) if time else (text, _("Please enter a time."))
	if kind == "Attach" and not is_own_private_file(text):
		return text, _("Please add the file again.")
	return text, None


def is_date(text: str) -> bool:
	try:
		return date.fromisoformat(text).isoformat() == text
	except ValueError:
		return False


def is_own_private_file(file_url: str) -> bool:
	"""True when the signed-in user uploaded *file_url* as a private file."""
	return bool(get_own_file(file_url))


def get_own_file(file_url: str) -> str | None:
	"""The private File at *file_url* that the signed-in user uploaded: one that is on no record yet, or else one in
	what they sent before, which is the camp's own from then on (`photos.keep_file`). Guests share one owner, so
	never one of theirs.
	"""
	user = frappe.session.user
	if user == "Guest":
		return None
	files = frappe.get_all(
		"File",
		filters={"file_url": file_url, "is_private": 1},
		fields=["name", "owner", "attached_to_doctype", "attached_to_name"],
	)
	own = [
		file
		for file in sorted(files, key=lambda file: bool(file.attached_to_doctype))
		if file.owner == user
		or (
			file.attached_to_doctype in ANSWERED
			and frappe.db.get_value(file.attached_to_doctype, file.attached_to_name, "owner") == user
		)
	]
	return own[0].name if own else None


def refuse_answers(errors: dict[str, str], labels: dict[str, str], attendee: str | None) -> None:
	frappe.local.response["answer_errors"] = {"attendee": attendee, "errors": errors}
	lines = [f"{labels.get(name, name)}: {error}" for name, error in errors.items()]
	frappe.throw("<br>".join(escape_html(line) for line in lines), title=_("Please check the answers"))


def attach_files(doc: Document, question_set: str) -> None:
	"""Attach the files of *doc*'s answers to *doc*, so that whoever may read *doc* can open them.

	Call it once `doc` is saved with the rows of `check_answers`, as the user who gave the answers.
	"""
	questions = frappe.get_cached_doc("Cmp Question Set", question_set).questions
	asked = {question.fieldname for question in questions if question.question_type == "Attach"}
	place = {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}
	for row in doc.answers:
		if row.question not in asked:
			continue
		if frappe.db.exists("File", {"file_url": row.answer, **place}):
			continue
		file = frappe.get_doc("File", get_own_file(row.answer))
		if file.attached_to_doctype:
			# Not `create_attachment_copy`, which refuses who may not read the file any more. Frappe finds the same
			# content, so the copy has the same address.
			copy = {"doctype": "File", "file_name": file.file_name, "is_private": 1, **place}
			copy["content"] = file.get_content(encodings=[])
			frappe.get_doc(copy).insert(ignore_permissions=True)
		else:
			file.update(place).save(ignore_permissions=True)
