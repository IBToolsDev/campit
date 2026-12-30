# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What is still open in a season, of its camp weeks that are over, and where somebody closes it."""

from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_camp.season_close import get_link_to_older, get_note, get_open_things
from campit.cmp_camp.seasons import get_chosen_season


def execute(filters: dict | None = None) -> tuple:
	columns = get_columns()
	season = get_chosen_season(filters)
	if not season:
		return columns, [], _("No camp week is over yet.")

	data = get_open_things(season)
	set_link_titles(columns, data)
	notes = [None if data else get_note(season), get_link_to_older(season)]
	return columns, data, " ".join([note for note in notes if note]) or None


def get_columns() -> list[dict]:
	return [
		{"fieldname": "what", "label": _("Still Open"), "fieldtype": "Data", "width": 140},
		{"fieldname": "detail", "label": _("Who or How Many"), "fieldtype": "Data", "width": 340},
		{
			"fieldname": "session",
			"label": _("Camp Week"),
			"fieldtype": "Link",
			"options": "Cmp Session",
			"width": 200,
		},
		{"fieldname": "action", "label": _("What to Do"), "fieldtype": "Data", "width": 240},
	]
