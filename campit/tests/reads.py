# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each way of Frappe to read a record, for the tests of the sealed doctypes."""

import frappe
from frappe import client
from frappe.api import handle
from frappe.core.doctype.data_export.exporter import export_data
from frappe.desk import reportview
from frappe.desk.doctype.number_card import number_card
from frappe.desk.form.load import get_docinfo, getdoc
from frappe.desk.listview import get_group_by_count
from frappe.desk.search import search_link
from frappe.utils import set_request
from frappe.utils.print_format import download_pdf
from frappe.www.printview import get_html_and_style

REFUSED = (frappe.PermissionError, frappe.DoesNotExistError)


def get_whitelisted(path: str):
	"""The method that a request for *path* runs."""
	return frappe.get_attr(frappe.override_whitelisted_method(path))


def request(method: str, path: str, **values) -> str:
	"""The answer of /api*path* to the signed-in user."""
	set_request(method=method, path=f"/api{path}")
	frappe.local.form_dict = frappe._dict(values)
	frappe.local.response = frappe._dict(docs=[])
	return handle(frappe.request).get_data(as_text=True)


def answer(call) -> str:
	"""All that the signed-in user gets from *call*, with what it puts into the response."""
	frappe.local.response = frappe._dict(docs=[])
	frappe.local.form_dict = frappe._dict()
	frappe.local.message_log = []
	found = call()
	return frappe.as_json([found, frappe.local.response, frappe.local.message_log])


def get_chart(doctype: str, person: str, **values) -> dict:
	"""A chart that no one has stored, as the browser asks for it."""
	chart = {
		"document_type": doctype,
		"based_on": "creation",
		"filters_json": frappe.as_json([[doctype, "person", "=", person]]),
		"group_by_type": "Count",
		"timespan": "Last Year",
		"time_interval": "Yearly",
		**values,
	}
	get_data = get_whitelisted("frappe.desk.doctype.dashboard_chart.dashboard_chart.get")
	return get_data(chart=chart, no_cache=1)


def get_reads(doctype: str, name: str, field: str, person: str, filters: dict | None = None) -> dict:
	"""{way: call} for each way of a browser to read *field* of the record *name*, which is about *person*, and which
	*filters* find when it has no field for the person.
	"""
	filters = filters or {"person": person}
	listed = {"doctype": doctype, "fields": ["name", field], "filters": filters}
	chart = {"filters_json": frappe.as_json([[doctype, key, "=", value] for key, value in filters.items()])}

	def view(function, **values):
		def call():
			form = {
				"doctype": doctype,
				"fields": frappe.as_json([f"`tab{doctype}`.`{field}`"]),
				"filters": "[]",
			}
			frappe.local.form_dict = frappe._dict({**form, **values})
			return function()

		return call

	return {
		"form": lambda: getdoc(doctype, name),
		"timeline": lambda: get_docinfo(doctype=doctype, name=name),
		"client.get": lambda: client.get(doctype, name),
		"client.get by person": lambda: client.get(doctype, filters=filters),
		"client.get_list": lambda: client.get_list(**listed),
		"client.get_value": lambda: client.get_value(doctype, field, filters),
		"client.get_count": lambda: client.get_count(doctype, filters),
		"client.validate_link": lambda: client.validate_link_and_fetch(doctype, name, [field]),
		"list": view(reportview.get),
		"list count": view(reportview.get_count),
		"report view": view(reportview.get, view="Report"),
		"export": view(reportview.export_query, file_format_type="CSV", title=doctype),
		"sidebar": lambda: reportview.get_sidebar_stats('["_user_tags"]', doctype),
		"group by": lambda: get_group_by_count(doctype, "[]", field),
		"link search": lambda: search_link(doctype, "Testfamily"),
		"print": lambda: get_html_and_style(doctype, name),
		"PDF": lambda: download_pdf(doctype, name),
		"data export": lambda: export_data(doctype=doctype, all_doctypes=False, with_data=True),
		"group by chart": lambda: get_chart(
			doctype, person, chart_type="Group By", group_by_based_on=field, **chart
		),
		"chart": lambda: get_chart(doctype, person, chart_type="Count", type="Line", **chart),
		"number card": lambda: number_card.get_result(
			{"document_type": doctype, "function": "Count", "filters_json": "[]"}, "[]"
		),
		"resource": lambda: request("GET", f"/resource/{doctype}/{name}"),
		"resource list": lambda: request("GET", f"/resource/{doctype}", fields=f'["{field}"]'),
		"v2": lambda: request("GET", f"/v2/document/{doctype}/{name}"),
		"v2 list": lambda: request("GET", f"/v2/document/{doctype}", fields=f'["{field}"]'),
	}
