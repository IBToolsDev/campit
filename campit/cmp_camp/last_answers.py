# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The answers of last time, with which a form opens: a correction, a form that is due again, and the questions of
Register Again.

Answers stay in the home that gave them. Whoever may not read them gets an empty form, and no word that there were any.
"""

import frappe

from campit.cmp_camp.household import get_guardians_for, speaks_for_themselves
from campit.cmp_camp.questions import is_blank, read_answer

# Nobody can know which tick is a promise, and a file is of its own day.
GIVEN_ANEW = ("Check", "Attach")


def can_read(
	reader: str | None,
	giver: str | None,
	attendee: str,
	given_in: str | None,
	household: str | None,
	is_confidential: bool = False,
) -> bool:
	"""True when *reader*, who answers about *attendee* for *household* now, may read what *giver* answered for the
	household *given_in*.

	That is the one who gave the answers, and the other guardians of a child. The answers to a confidential form are for
	the one who gave them. So are those about someone of adult age, who reads none that a parent gave before the birthday.
	"""
	if not reader or (given_in or None) != (household or None):
		return False
	if reader == giver:
		return True
	if is_confidential or speaks_for_themselves(attendee):
		return False
	return {reader, giver} <= set(get_guardians_for(attendee, household))


def get_fitting(question_set: str, rows: list, is_correction: bool = False) -> dict:
	"""{answers, open}: the *rows* of Cmp Answer that still fit the questions of *question_set*, {answer name: answer},
	and the names of the questions that were answered and have to be answered again.

	An answer fits when the question reads the same and takes it today. Only a correction keeps ticks and files.
	"""
	given = {row.question: row for row in rows}
	answers, left = {}, []
	for question in frappe.get_cached_doc("Cmp Question Set", question_set).questions:
		name, row = question.fieldname, given.get(question.fieldname)
		if not row or is_blank(question, row.answer):
			continue
		text, error = read_answer(question, row.answer)
		is_anew = question.question_type in GIVEN_ANEW and not is_correction
		if error or is_anew or row.label != question.label:
			left.append(name)
		else:
			answers[name] = text
	return {"answers": answers, "open": left}
