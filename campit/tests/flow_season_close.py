# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The season that flow_tests/test_season_close.py closes: one camp week that is over, with a camper whose parent has an
email address, and an incident that nobody has reviewed.
"""

import frappe
from dateutil.relativedelta import relativedelta
from frappe.utils import add_days, getdate

from campit.cmp_camp.derived import ADULT, CHILD, get_season
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.setup.sample_data import delete_documents
from campit.tests.flow_season import ACCOUNT
from campit.tests.flow_users import check_site
from campit.tests.people import make_household, make_person
from campit.tests.test_sample_data import make_email_account

FAMILY, WEEK = "Flowclose", "Flow Close Week"


def make() -> dict[str, str]:
	"""Make it anew. Returns {incident}: its name."""
	remove()
	make_email_account()
	start = get_season(getdate() - relativedelta(years=1))[0] + relativedelta(months=10)
	week = make_open_session(title=WEEK, start_date=start, end_date=add_days(start, 5))
	mother = make_person("Lydia", 40, last_name=FAMILY, primary_email="flow-close@example.com")
	child = make_person("Clara", 9, last_name=FAMILY)
	household = make_household(FAMILY, {mother.name: ADULT, child.name: CHILD}, primary_contact=mother.name)
	make_registration(week, child, household=household.name, override_reason="A flow test")
	return {"incident": make_incident(child.name, event=week.name).name}


def remove() -> None:
	check_site()
	people = frappe.get_all("Cmp Person", filters={"last_name": FAMILY}, pluck="name")
	sessions = frappe.get_all("Cmp Session", filters={"title": WEEK}, fields=["name", "start_date"])
	keys = [f"thanks-{get_season(session.start_date)[0]}" for session in sessions]
	delete_documents("Cmp Message", {"send_key": ("in", keys)})
	delete_documents("Cmp Message", {"subject": ("like", f"{FAMILY}%")})
	names = [session.name for session in sessions]
	for doctype, field in (("Cmp Incident", "event"), ("Cmp Registration", "event"), ("Cmp Session", "name")):
		delete_documents(doctype, {field: ("in", names)})
	delete_documents("Cmp Household", {"family_name": FAMILY})
	delete_documents("Cmp Person", {"name": ("in", people)})
	delete_documents("Email Account", {"name": ACCOUNT})
