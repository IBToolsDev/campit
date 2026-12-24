# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the campers of one camp week showed in the water, cabin by cabin. A level counts only for the camp week in which
someone tested it, so a camper of last summer begins with Not Tested.
"""

from frappe import _

from campit.cmp_camp.reports import get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.seats import CONFIRMED


def execute(filters: dict | None = None):
	filters = filters or {}
	# One camp week: the chosen one, or else the next.
	sessions = dict(list(get_sessions(filters.get("session")).items())[:1])
	campers = get_registrations(sessions, ["cabin", "swim_level", "swim_tested_on"], CONFIRMED, is_staff=0)
	data = [
		{
			"attendee": camper.attendee,
			"cabin": camper.cabin,
			"swim_level": _(camper.swim_level) if camper.swim_level else _("Not Tested"),
			"swim_tested_on": camper.swim_tested_on,
			"registration": camper.name,
		}
		# Those without a cabin come last.
		for camper in sorted(campers, key=lambda camper: (not camper.cabin, camper.cabin or ""))
	]
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	columns = [
		("attendee", _("Name"), "Link", "Cmp Person", 180),
		("cabin", _("Cabin"), "Link", "Cmp Cabin", 120),
		("swim_level", _("Swim Level"), "Data", None, 130),
		("swim_tested_on", _("Swim Test On"), "Date", None, 120),
		("registration", _("Registration"), "Link", "Cmp Registration", 130),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]
