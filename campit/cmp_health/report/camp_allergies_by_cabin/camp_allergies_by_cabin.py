# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The allergies and the diet of the campers and the staff of one camp week, cabin by cabin.

Whoever has a health form that nobody finished stands there too, because nobody knows yet.
"""

import frappe
from frappe import _

from campit.cmp_camp.reports import get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.flags import SHOWN, get_flags
from campit.cmp_health.reports import make_columns


def execute(filters: dict | None = None):
	frappe.only_for("Camp Health")
	# One camp week: the chosen one, or else the next.
	sessions = dict(list(get_sessions((filters or {}).get("session")).items())[:1])
	places = get_registrations(sessions, ["cabin"], CONFIRMED)
	start = next((week.start_date for week in sessions.values()), None)
	flags = get_flags([place.attendee for place in places], start)
	data = [row for place in places if (row := get_row(place, flags[place.attendee]))]
	data.sort(key=lambda row: (not row["cabin"], row["cabin"] or ""))
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	return make_columns(
		[
			("cabin", _("Cabin"), "Link", "Cmp Cabin", 120),
			("person", _("Name"), "Link", "Cmp Person", 170),
			("selection", _("Selection"), "Data", None, 120),
			("epinephrine", _("Epinephrine"), "Data", None, 110),
			("severity", _("Severity"), "Data", None, 110),
			("allergies", _("Allergies"), "Data", None, 240),
			("food_allergies", _("Food Allergies"), "Data", None, 240),
			("diet", _("Diet"), "Data", None, 200),
			("health_form", _("Health Form"), "Data", None, 130),
		]
	)


def get_row(place: frappe._dict, flags: dict) -> dict | None:
	"""None for someone of whom the camp knows that they have neither an allergy nor a diet."""
	before = flags["before_change"]
	is_known = flags["is_confirmed"] and flags["has_allergies"] is not None
	told = {field for field in SHOWN if flags[field] or before.get(field)}
	if is_known and not flags["has_allergies"] and not told:
		return None
	return {
		"cabin": place.cabin,
		"person": place.attendee,
		"selection": place.selection,
		"epinephrine": get_epinephrine(flags),
		"severity": with_before(
			translate(flags["allergy_severity"]), translate(before.get("allergy_severity"))
		),
		"allergies": with_before(flags["allergies"], before.get("allergies"))
		if told & {"allergies", "food_allergies"}
		else get_silence(flags, is_known),
		"food_allergies": with_before(flags["food_allergies"], before.get("food_allergies")),
		"diet": with_before(flags["diet"], before.get("diet")),
		"health_form": _("Finished") if flags["is_confirmed"] else _("Not finished"),
	}


def get_silence(flags: dict, is_known: bool) -> str | None:
	"""What an empty answer about allergies means."""
	if flags["has_allergies"]:
		return _("The family did not say which.")
	return None if is_known else _("Allergies not known")


def get_epinephrine(flags: dict) -> str | None:
	"""Until the nurse reads the new answer, the old Yes stays beside it."""
	needs = flags["needs_epinephrine"]
	answer = _("Yes") if needs else _("Not answered") if needs is None and flags["has_allergies"] else None
	return with_before(answer, _("Yes") if flags["before_change"].get("needs_epinephrine") else None)


def with_before(value: str | None, before: str | None) -> str | None:
	if not before:
		return value
	before = _("Before the family changed it: {0}").format(before)
	return f"{value} ({before})" if value else before


def translate(value: str | None) -> str | None:
	return _(value) if value else None
