# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp weeks that flow_tests/test_public_sessions.py opens, made and removed with bench execute."""

import frappe
from frappe.utils import add_days, nowdate

from campit.tests.flow_users import check_site

TITLE = "Flow Week"
WEEKS = {
	f"{TITLE} Junior": {
		"min_grade": "Grade 3",
		"max_grade": "Grade 5",
		"description": "A week in the woods with games, swimming and Bible lessons.",
		"items": [{"item": "Camp Shirt"}],
	},
	f"{TITLE} Later": {"sign_ups_open_on": "2999-01-01 09:00:00"},
}


def make() -> None:
	check_site()
	remove()
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	for number, (title, values) in enumerate(WEEKS.items()):
		start = add_days(nowdate(), 30 + 7 * number)
		session = frappe.get_doc(
			doctype="Cmp Session",
			title=title,
			session_type="Resident Week",
			start_date=start,
			end_date=add_days(start, 5),
			capacity=40,
			publish=1,
			**values,
		)
		session.add_preset_rows()
		session.insert()


def remove() -> None:
	check_site()
	for name in frappe.get_all("Cmp Session", filters={"title": ("like", f"{TITLE}%")}, pluck="name"):
		frappe.delete_doc(
			"Cmp Session", name, force=True, ignore_permissions=True, delete_permanently=True
		)
