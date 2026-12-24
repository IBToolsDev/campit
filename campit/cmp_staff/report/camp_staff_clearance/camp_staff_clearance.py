# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who of the staff is cleared for which camp week, with each check that they need and the forms that are missing."""

from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_staff.clearance import CALL_THE_CAMP, DONE
from campit.cmp_staff.reports import describe, get_clearance


def execute(filters: dict | None = None):
	filters = filters or {}
	places = get_clearance(filters.get("session"))
	if filters.get("only_not_cleared"):
		places = [place for place in places if not place.is_cleared]
	# The name of a type can hold any letter, so a column has a number.
	types = {
		check_type: f"check_{number}"
		for number, check_type in enumerate(sorted({name for place in places for name in place.checks}))
	}
	data = [
		{
			"attendee": place.attendee,
			"selection": place.selection,
			"session": place.event,
			"is_cleared": _("Yes") if place.is_cleared else _("No"),
			"missing": ", ".join(place.missing),
			"registration": place.name,
			**{types[name]: describe(check) for name, check in place.checks.items()},
			# For the colors.
			"states": {
				"is_cleared": DONE if place.is_cleared else CALL_THE_CAMP,
				**{types[name]: check.state for name, check in place.checks.items()},
			},
		}
		for place in places
	]
	columns = get_columns(types)
	set_link_titles(columns, data)
	return columns, data


def get_columns(types: dict[str, str]) -> list[dict]:
	columns = [
		("attendee", _("Name"), "Link", "Cmp Person", 180),
		("selection", _("Position"), "Data", None, 120),
		("session", _("Camp Week"), "Link", "Cmp Session", 180),
		("is_cleared", _("Cleared"), "Data", None, 90),
		*((fieldname, name, "Data", None, 200) for name, fieldname in types.items()),
		("missing", _("Forms Missing"), "Data", None, 220),
		("registration", _("Registration"), "Link", "Cmp Registration", 130),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]
