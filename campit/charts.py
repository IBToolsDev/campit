# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The data of a dashboard chart, within what the reader may open."""

from datetime import date
from typing import Any

import frappe
from frappe import _
from frappe.desk.doctype.dashboard_chart import dashboard_chart
from frappe.utils import getdate


@frappe.whitelist(methods=["GET", "POST"])
def get_chart(
	chart_name: str | None = None,
	chart: str | dict[str, Any] | None = None,
	no_cache: bool | int | None = None,
	filters: str | list | dict[str, Any] | None = None,
	from_date: str | date | None = None,
	to_date: str | date | None = None,
	timespan: str | None = None,
	time_interval: str | None = None,
	heatmap_year: str | int | None = None,
	refresh: bool | int | None = None,
) -> dict[str, Any]:
	"""Frappe's `dashboard_chart.get`, which this replaces (override_whitelisted_methods).

	Frappe keeps the numbers of a chart once for every reader, and gives a Heatmap by its own rules. Some of
	Campit's records show only to some readers, so a chart of them is counted anew each time and has no Heatmap.
	"""
	stored = frappe.get_doc("Dashboard Chart", chart_name).as_dict() if chart_name else None
	asked = frappe._dict(stored or frappe.parse_json(chart))
	if not is_of_campit(asked.document_type):
		if asked.type == "Heatmap":
			frappe.has_permission(asked.document_type, "read", throw=True)
		return dashboard_chart.get(
			chart_name=chart_name,
			chart=chart,
			no_cache=no_cache,
			filters=filters,
			from_date=from_date,
			to_date=to_date,
			timespan=timespan,
			time_interval=time_interval,
			heatmap_year=heatmap_year,
			refresh=refresh,
		)

	if asked.type == "Heatmap":
		frappe.throw(
			_("There is no heatmap of camp records. Please choose another type of chart."),
			frappe.PermissionError,
		)
	from_date, to_date = from_date or asked.from_date, to_date or asked.to_date
	asked.update(
		filters_json=filters or asked.filters_json,
		from_date=getdate(from_date) if from_date else None,
		to_date=getdate(to_date) if to_date else None,
		timespan=timespan or asked.timespan,
		time_interval=time_interval or asked.time_interval,
	)
	return dashboard_chart.get(chart=asked, no_cache=1)


def is_of_campit(doctype: str | None) -> bool:
	return bool(doctype) and frappe.get_meta(doctype).module in frappe.get_module_list("campit")
