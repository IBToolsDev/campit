# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rules for reports: who may open one, and which data a printed report may hold."""

from frappe.tests import UnitTestCase

from campit.navigation import MONEY_DOCTYPES
from campit.sealed import PRINTABLE_DOCTYPES, SEALED_DOCTYPES
from campit.tests.shipped import APP_DIR, get_doctypes, get_shipped


def get_problems(report: dict, doctypes: dict[str, dict]) -> list[str]:
	reference = report["ref_doctype"]
	problems = []
	# A report on a printable doctype offers Print and PDF, which copy health data into an Access Log.
	if reference in PRINTABLE_DOCTYPES:
		problems.append(f"do not base a report on {reference}")
	# Frappe refuses a role that the report names and that has no report right on the doctype.
	if reference in doctypes:
		reporting = {row["role"] for row in doctypes[reference].get("permissions", []) if row.get("report")}
		problems += [
			f"{row['role']} has no report right on {reference}"
			for row in report.get("roles", [])
			if row["role"] not in reporting
		]
	return problems


def uses_database_date(source: str) -> bool:
	"""The database clock can be a day off the site's time zone."""
	return "CURDATE" in source.upper()


class TestReports(UnitTestCase):
	def test_every_report_opens_for_its_roles(self):
		doctypes = get_doctypes()
		found = {
			report["name"]: problems
			for report in get_shipped("Report")
			if (problems := get_problems(report, doctypes))
		}
		self.assertEqual(found, {})

	def test_reports_use_the_date_of_the_site(self):
		files = [*APP_DIR.glob("*/report/*/*.py"), *APP_DIR.glob("*/report/*/*.json")]
		self.assertEqual([path.name for path in files if uses_database_date(path.read_text())], [])
		self.assertTrue(uses_database_date("where start_date > curdate()"))

	def test_each_breach_is_found(self):
		doctypes = {"Cmp Medication": {"permissions": [{"role": "Camp Health", "report": 1}]}}
		report = {"ref_doctype": "Cmp Medication", "roles": [{"role": "Camp Manager"}]}
		self.assertEqual(
			get_problems(report, doctypes),
			[
				"do not base a report on Cmp Medication",
				"Camp Manager has no report right on Cmp Medication",
			],
		)


class TestExport(UnitTestCase):
	def test_every_open_record_type_can_be_reported_and_exported(self):
		"""By Camp Manager, and money by Camp Finance."""
		missing = []
		for name, doctype in get_doctypes().items():
			if doctype.get("istable") or doctype.get("issingle") or name in SEALED_DOCTYPES:
				continue
			role = "Camp Finance" if name in MONEY_DOCTYPES else "Camp Manager"
			for row in doctype["permissions"]:
				# A higher level only opens more fields.
				is_main = row["role"] == role and not row.get("permlevel")
				if is_main and not (row.get("report") and row.get("export")):
					missing.append(name)
		self.assertEqual(missing, [])
