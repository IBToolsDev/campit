# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whether someone may serve in a camp week, by the staff checks that the camp has of them.

Each function reads sealed records and checks nobody: the caller does that first. Only a Camp Manager may read what they
return. Other code uses the answer of `is_cleared`, and staff read about their own checks at most that one is needed or
under way, or that they should call the camp. Nobody writes to them that a result was Not Cleared.

Of each type the newest result counts, by Completed On, and of one day the worst. It counts on a day when it is Cleared
and Expires On is not before that day. For a camp week that is its last day, so a card that ends on Wednesday does not
cover the week. The functions look at Expires On themselves: a daily job (expiry.py) that did not run lets nobody in.
"""

from collections.abc import Iterable
from datetime import date

import frappe
from frappe.utils import getdate

from campit.cmp_camp.household import is_grown
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import (
	CLEARED,
	EXPIRED,
	NOT_CLEARED,
	PENDING,
	REQUESTED,
)
from campit.cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type import (
	BACKGROUND_CHECK,
	is_required_for,
)

CHECK, CHECK_TYPE = "Cmp Background Check", "Cmp Background Check Type"
# What a check is for a camp week. The state Expired is also a check that ends before the last day.
DONE, CALL_THE_CAMP, WAITING, MISSING = "Done", "Call the Camp", "Waiting", "Missing"


def get_required_types(selection: str | None) -> list[frappe._dict]:
	"""The types that someone in the staff selection *selection* needs: name, kind and adults_only."""
	return [
		frappe._dict(name=row.name, kind=row.kind, adults_only=row.adults_only)
		for row in get_types()
		if is_required_for(row, selection)
	]


def get_check_states(person: str, selection: str | None, last_day: date | str) -> list[frappe._dict]:
	"""What *person* has of each type that they need as *selection* in a camp week until *last_day*, and of each type
	that keeps them from every position: {check_type, kind, state, expires_on}.

	The state is DONE, CALL_THE_CAMP after a Not Cleared, WAITING, EXPIRED or MISSING.
	"""
	return Checks([person]).get_states(person, selection, last_day)


def is_cleared(person: str, selection: str | None, last_day: date | str) -> bool:
	"""True when *person* may serve as *selection* in a camp week until *last_day*."""
	return Checks([person]).is_cleared(person, selection, last_day)


def get_cleared(rows: Iterable[frappe._dict]) -> dict[str, bool]:
	"""{registration: whether its person is cleared} for *rows* of staff registrations with name, attendee, selection
	and event.
	"""
	rows = list(rows)
	weeks = {"name": ("in", list({row.event for row in rows}))}
	last_days = dict(frappe.get_all("Cmp Session", filters=weeks, fields=["name", "end_date"], as_list=True))
	checks = Checks({row.attendee for row in rows})
	return {
		row.name: checks.is_cleared(row.attendee, row.selection, last_days.get(row.event)) for row in rows
	}


class Checks:
	"""The checks of *people*, read once."""

	def __init__(self, people: Iterable[str]):
		people = list(people)
		self.types = get_types()
		born = ["name", "life_stage", "birth_date"]
		self.people = {row.name: row for row in frappe.get_all("Cmp Person", {"name": ("in", people)}, born)}
		self.newest: dict[tuple[str, str], frappe._dict] = {}
		self.open: set[tuple[str, str]] = set()
		fields = ["name", "person", "check_type", "status", "completed_on", "expires_on"]
		for row in frappe.get_all(CHECK, filters={"person": ("in", people)}, fields=fields):
			key = (row.person, row.check_type)
			if row.status in (REQUESTED, PENDING):
				self.open.add(key)
			elif key not in self.newest or get_rank(row) > get_rank(self.newest[key]):
				self.newest[key] = row

	def is_cleared(self, person: str | None, selection: str | None, last_day: date | str | None) -> bool:
		# Without the day or the person nobody can say yes.
		return bool(person and last_day) and all(
			row.state == DONE for row in self.get_states(person, selection, last_day)
		)

	def get_states(self, person: str, selection: str | None, last_day: date | str) -> list[frappe._dict]:
		states = []
		for check_type in self.types:
			newest = self.newest.get((person, check_type.name))
			if self.is_needed(check_type, newest, person, selection, last_day):
				states.append(
					frappe._dict(
						check_type=check_type.name,
						kind=check_type.kind,
						state=self.get_state((person, check_type.name), last_day),
						expires_on=newest and newest.expires_on,
					)
				)
		return states

	def is_needed(self, check_type, newest, person: str, selection: str | None, last_day) -> bool:
		"""True for a type that *selection* needs, and for each Not Cleared that keeps *person* from every position."""
		is_refused = newest and newest.status == NOT_CLEARED
		if is_refused and check_type.kind == BACKGROUND_CHECK:
			return True
		if not is_required_for(check_type, selection):
			return False
		return bool(is_refused or not check_type.adults_only or not self.is_minor(person, last_day))

	def is_minor(self, person: str, on_date: date | str) -> bool:
		"""True for someone who is under age on *on_date*. Without a birth date nobody knows, so then it is False and
		the check stays required.
		"""
		about = self.people.get(person)
		return bool(about and about.birth_date) and not is_grown(about.life_stage, about.birth_date, on_date)

	def get_state(self, key: tuple[str, str], last_day: date | str) -> str:
		newest = self.newest.get(key)
		if newest and is_current(newest, last_day):
			return DONE
		if newest and newest.status == NOT_CLEARED:
			return CALL_THE_CAMP
		if key in self.open:
			return WAITING
		return EXPIRED if newest else MISSING


def get_types() -> list[frappe._dict]:
	fields = ["name", "kind", "required_for", "positions", "adults_only", "is_active"]
	return frappe.get_all(CHECK_TYPE, fields=fields, order_by="name")


def get_rank(result: frappe._dict) -> tuple:
	"""What makes *result* the one that counts: a later day, and on one day the worse one. An earlier Expires On is
	worse too, so that it does not matter whether the daily job has set Expired already.
	"""
	severity = (CLEARED, EXPIRED, NOT_CLEARED).index(result.status)
	return result.completed_on, severity, -(result.expires_on or date.max).toordinal()


def is_current(result: frappe._dict, day: date | str) -> bool:
	return result.status == CLEARED and (not result.expires_on or result.expires_on >= getdate(day))
