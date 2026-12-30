# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp of flow_tests/test_next_season.py: the family of flow_again.py after its only camp week, with an incident that
nobody has reviewed, a volunteer who still has the gate and, at a paid camp, money that nobody has paid.
"""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.payment_mode import FREE
from campit.roles import GATE_PROFILE, GATE_ROLE
from campit.tests import flow_again
from campit.tests.flow_camp import FAMILY, WEEK, delete_where
from campit.tests.flow_season import OWN_WEEKS, remove_emails, take_jobs
from campit.tests.flow_users import add_person, check_site, delete, get_email, get_user, remove_people
from campit.tests.people import make_person, make_user
from campit.tests.test_sample_data import make_email_account

PRICE = 150
VOLUNTEER = "Joel"
# These flow users can always work at the gate, and here only the volunteer can.
GATE_USERS = (GATE_ROLE, GATE_PROFILE)


def make(mode: str = FREE) -> dict[str, str]:
	"""Make it anew, for a camp where families pay by *mode*. Returns the names of {anna, volunteer, incident}."""
	remove()
	make_email_account()
	children, week = flow_again.make_last_season(WEEK, mode, 0 if mode == FREE else PRICE)
	week.reload().update({"title": f"{WEEK} {week.start_date.year}"}).save()
	remove_people([get_user(name).name for name in GATE_USERS])
	volunteer = make_person(VOLUNTEER, 30, last_name=FAMILY, user=make_user(GATE_PROFILE))
	incident = make_incident(children["Anna"], event=week.name)
	# What the tests before left for the background is about records that are gone.
	frappe.db.commit()
	take_jobs()
	return {"anna": children["Anna"], "volunteer": volunteer.name, "incident": incident.name}


def pay() -> None:
	"""The family pays for last season with a check."""
	household = frappe.db.get_value("Cmp Household", {"family_name": FAMILY}, "name")
	payment = {"household": household, "amount": 2 * PRICE, "payment_method": "Check", "status": "Paid"}
	frappe.new_doc("Cmp Payment").save_by_code(**payment, received_on=nowdate())


def remove() -> None:
	check_site()
	delete_where("Cmp Message", {"owner": get_email("Camp Office")})
	delete_where("Cmp Incident", {"event.title": OWN_WEEKS})
	users = frappe.get_all("Cmp Person", {"first_name": VOLUNTEER, "last_name": FAMILY}, pluck="user")
	flow_again.remove()
	remove_emails()
	for user in users:
		delete("User", user)
	for name in GATE_USERS:
		user = get_user(name)
		if not frappe.db.exists("Cmp Person", {"user": user.name}):
			add_person(name, user)
