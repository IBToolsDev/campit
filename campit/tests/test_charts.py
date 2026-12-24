# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The numbers of a chart go only to those who may read the records behind them."""

from unittest.mock import patch

import frappe
from frappe.desk.doctype.dashboard_chart import dashboard_chart
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.tests.people import make_household, make_person, make_user

FRAPPES = "frappe.desk.doctype.dashboard_chart.dashboard_chart.get"


def get_chart(**values) -> dict:
	"""What a request for the numbers of a chart gets."""
	return frappe.call(frappe.get_attr(frappe.override_whitelisted_method(FRAPPES)), **values)


class TestCharts(RegistrationTestCase):
	def setUp(self):
		super().setUp()
		child = make_person("Anna", 10)
		session = make_open_session(start_date=add_days(nowdate(), 9), end_date=add_days(nowdate(), 12))
		make_registration(session, child, household=make_household("Chartfamily", {child.name: "Child"}).name)
		self.filters = [["Cmp Registration", "attendee", "=", child.name]]
		self.office, self.nobody = make_user("Camp Office"), make_user("Camp Family")
		self.chart = {
			"chart_name": "Test Registrations",
			"document_type": "Cmp Registration",
			"chart_type": "Count",
			"type": "Bar",
			"based_on": "creation",
			"timespan": "Last Year",
			"time_interval": "Yearly",
			"timeseries": 1,
			"filters_json": frappe.as_json(self.filters),
		}
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_chart_counts_for_whoever_reads_the_records(self):
		stored = frappe.get_doc({"doctype": "Dashboard Chart", **self.chart}).insert().name
		key = f"chart-data:{stored}"
		self.addCleanup(frappe.cache.delete_value, key)
		week = {"timespan": "Last Week", "time_interval": "Daily", "filters": frappe.as_json(self.filters)}
		dates = {"from_date": add_days(nowdate(), -3), "to_date": add_days(nowdate(), 1)}
		asks = {
			"by its name": {"chart_name": stored},
			"as the browser has it": {"chart": frappe.as_json({**self.chart, "name": stored})},
			"with what the reader chose": {"chart_name": stored, **week},
			"between two days": {
				"chart_name": stored,
				"timespan": "Select Date Range",
				"time_interval": "Daily",
				**dates,
			},
		}
		for way, ask in asks.items():
			with self.subTest(way):
				frappe.set_user(self.office)
				self.assertEqual(sum(get_chart(**ask)["datasets"][0]["values"]), 1)
				frappe.set_user(self.nobody)
				self.assertRaises(frappe.PermissionError, get_chart, **ask)
				self.assertIsNone(frappe.cache.get_value(key))

		frappe.set_user(self.office)
		self.assertGreater(
			len(get_chart(chart_name=stored, **week)["labels"]), len(get_chart(chart_name=stored)["labels"])
		)

	def test_camp_records_have_no_heatmap(self):
		frappe.set_user(self.office)
		for doctype in ("Cmp Registration", "Cmp Answer", "Cmp Health Profile"):
			with self.subTest(doctype):
				chart = {**self.chart, "document_type": doctype, "type": "Heatmap"}
				self.assertRaises(frappe.PermissionError, get_chart, chart=chart)

	def test_a_heatmap_of_something_else_needs_the_right_to_read(self):
		heatmap = {**self.chart, "document_type": "Role", "type": "Heatmap", "filters_json": "[]"}
		with patch.object(dashboard_chart, "get", return_value={"dataPoints": {}}) as frappes:
			frappe.set_user(self.nobody)
			self.assertRaises(frappe.PermissionError, get_chart, chart=heatmap)
			frappes.assert_not_called()

			frappe.set_user("Administrator")
			self.assertEqual(get_chart(chart=heatmap, heatmap_year=2026, refresh=1), {"dataPoints": {}})
			given = {name: value for name, value in frappes.call_args.kwargs.items() if value is not None}
			self.assertEqual(given, {"chart": heatmap, "heatmap_year": 2026, "refresh": 1})
