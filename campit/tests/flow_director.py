# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp day of flow_tests/test_director.py, made with bench execute: the families of flow_camp_day.py, and what a
director looks after.

Ben, Mia, Sam, Zoe and Gus are at camp, and nobody released Max of the day camp yesterday. Lea, Eva and Tom have an
email address, and Ida, the mother of Gus, has none.
"""

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_queue.email_queue import EmailQueue
from frappe.utils import now_datetime

from campit.cmp_camp import delivery
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.setup.sample_data import delete_documents
from campit.tests import flow_camp_day, flow_gate, flow_season
from campit.tests.flow_staff_app import COUNSELOR, FAMILY, WEEK
from campit.tests.flow_users import get_email, get_user
from campit.tests.test_sample_data import make_email_account

OFFICE = "Camp Office"
COMPLAINT, SECRET = "Headache", "What the kitchen helper said"
WITH_ADDRESS = {"Lea": "Flowgate", "Eva": "Flowriver", "Tom": "Flowriver", "Micah": FAMILY}


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {title or first name: name} of the camp weeks and registrations."""
	remove_messages()
	campers = flow_camp_day.make()
	make_email_account()
	for first_name, last_name in WITH_ADDRESS.items():
		person = {"first_name": first_name, "last_name": last_name}
		frappe.db.set_value("Cmp Person", person, "primary_email", get_email(first_name))

	flow_gate.let_in(["Ben", "Mia", "Sam", "Zoe", "Gus"])
	flow_gate.forget("Max")
	zoe = flow_camp_day.get_person(campers["Zoe"])
	visit = {"person": zoe, "event": campers[WEEK], "visit_on": now_datetime(), "complaint": COMPLAINT}
	frappe.get_doc({"doctype": "Cmp Health Visit", **visit}).insert()

	ben = flow_camp_day.get_person(campers["Ben"])
	for values in ({"severity": "Urgent"}, {"is_confidential": 1, "narrative": SECRET}):
		incident = make_incident(ben, incident_type="Safety", event=campers[WEEK], **values)
		incident.db_set("reported_by", get_user(COUNSELOR).name)
	frappe.db.commit()
	flow_season.take_jobs()
	return campers


def deliver() -> dict[str, list[str]]:
	"""Do the background work for the messages of the office, with an email service that takes every email. Returns
	{address: the subjects of its emails}.
	"""
	with patch.object(EmailQueue, "send", lambda email: email.db_set("status", "Sent")):
		for name in frappe.get_all("Cmp Message", filters=get_own(), pluck="name"):
			delivery.deliver(name)

	emails = {}
	for address, subject in frappe.get_all(
		"Communication", {"recipients": flow_season.FLOW_ADDRESS}, ["recipients", "subject"], as_list=True
	):
		emails.setdefault(address, []).append(subject)
	return emails


def get_own() -> dict[str, str]:
	return {"owner": get_user(OFFICE).name}


def remove() -> None:
	remove_messages()
	flow_camp_day.remove()


def remove_messages() -> None:
	delete_documents("Cmp Message", get_own())
	flow_season.remove_emails()
	flow_season.take_jobs()
