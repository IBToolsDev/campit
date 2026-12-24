# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The columns and the date filters that the money reports share."""

from datetime import date

from frappe.utils import getdate


def text(fieldname: str, label: str, fieldtype: str = "Data") -> dict:
	return {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": 130}


def money(fieldname: str, label: str) -> dict:
	return text(fieldname, label, "Currency")


def is_in_range(day: date, filters: dict | None) -> bool:
	"""True when *day* is within the From Date and To Date of *filters*, both of which may be left out."""
	start, end = (filters or {}).get("from_date"), (filters or {}).get("to_date")
	return (not start or day >= getdate(start)) and (not end or day <= getdate(end))
