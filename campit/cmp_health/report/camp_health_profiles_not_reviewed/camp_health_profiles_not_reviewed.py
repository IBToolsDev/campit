# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The health forms that the nurse has to review, the next camp week first."""

from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_health.reports import get_not_reviewed


def execute(filters: dict | None = None):
	columns, data = get_columns(), get_not_reviewed((filters or {}).get("session"))
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	columns = [
		("profile", _("Health Form"), "Link", "Cmp Health Profile", 200),
		("session", _("Camp Week"), "Link", "Cmp Session", 200),
		("selection", _("Selection"), "Data", None, 120),
		("review_status", _("Review"), "Data", None, 150),
		("finished_on", _("Finished On"), "Date", None, 120),
		("reviewed_on", _("Last Review"), "Date", None, 120),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]
