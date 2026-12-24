# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rules for reports: who may open one, and which data a printed report may hold."""

from frappe.tests import UnitTestCase

from campit.navigation import MONEY_DOCTYPES
from campit.sealed import SEALED_DOCTYPES
from campit.tests.shipped import APP_DIR, get_doctypes, get_shipped

# The modules whose every report is about health data or staff checks.
SEALED_MODULES = ("Cmp Health", "Cmp Staff")


def get_problems(report: dict, doctypes: dict[str, dict]) -> list[str]:
	reference = report["ref_doctype"]
	rows = doctypes.get(reference, {}).get("permissions", [])
	problems = []
	if report["module"] in SEALED_MODULES and reference not in SEALED_DOCTYPES:
		problems.append(f"{reference} is not sealed")
	if reference in SEALED_DOCTYPES:
		# These rights offer Print, PDF and Export on the report. A print copies sealed data into an Access Log.
		problems += [
			f"{row['role']} may {right} {reference}, so base the report on another sealed doctype"
			for row in rows
			for right in ("print", "export", "email")
			if row.get(right)
		]
		if report.get("prepared_report") or not report.get("disable_prepared_report_automation"):
			problems.append("a prepared report would keep sealed data in a file")
	# Frappe refuses a role that the report names and that has no report right on the doctype.
	if reference in doctypes:
		reporting = {row["role"] for row in rows if row.get("report")}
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
		row = {"role": "Camp Health", "report": 1, "print": 1}
		doctypes = {"Cmp Medication": {"permissions": [row]}}
		report = {
			"ref_doctype": "Cmp Medication",
			"module": "Cmp Health",
			"roles": [{"role": "Camp Manager"}],
		}
		self.assertEqual(
			get_problems(report, doctypes),
			[
				"Camp Health may print Cmp Medication, so base the report on another sealed doctype",
				"a prepared report would keep sealed data in a file",
				"Camp Manager has no report right on Cmp Medication",
			],
		)
		self.assertIn("Cmp Person is not sealed", get_problems({**report, "ref_doctype": "Cmp Person"}, {}))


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
