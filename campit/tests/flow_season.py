# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The season of flow_tests/test_season.py, made with bench execute: the church group and the families of
flow_groups.py and flow_camp.py, with a neighbor who has a login too.

The flow user New Family is Naomi, the mother of Clara, who waits for the place that Anna has, and of Levi.
"""

import time

import frappe
from frappe.model import no_value_fields
from frappe.utils.background_jobs import execute_job, get_jobs, get_queue, get_queue_list

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_sending import get_queued
from campit.setup.sample_data import delete_documents
from campit.tests import flow_groups
from campit.tests.flow_camp import FAMILY, WEEK
from campit.tests.flow_users import NEW_FAMILY, get_email, get_user
from campit.tests.people import make_person
from campit.tests.test_sample_data import make_email_account

ACCOUNT = "Camp Test"
FLOW_ADDRESS = ("like", get_email("%"))
OWN_WEEKS = ("like", f"{WEEK}%")


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {code, group} of the church group and {title: name} of the camp weeks."""
	remove()
	make_email_account()
	group = flow_groups.make()

	login = get_user(NEW_FAMILY)
	naomi = make_person("Naomi", 38, last_name=FAMILY, user=login.name, primary_email=login.email)
	levi = make_person("Levi", 11, last_name=FAMILY, gender="Male")
	next_door = frappe.get_doc("Cmp Household", {"family_name": f"{FAMILY} Next Door"})
	next_door.append("members", {"member": naomi.name, "household_role": ADULT})
	next_door.append("members", {"member": levi.name, "household_role": CHILD})
	next_door.primary_contact = naomi.name
	next_door.save()

	frappe.db.commit()
	take_jobs()
	weeks = frappe.get_all("Cmp Session", filters={"title": OWN_WEEKS}, fields=["title", "name"])
	return {**group, **{week.title: week.name for week in weeks}}


def register(first_name: str, week: str) -> dict[str, str]:
	"""Register a child in the camp week with the title *week*, as the office does. Returns {name}."""
	child = frappe.get_doc("Cmp Person", {"first_name": first_name, "last_name": FAMILY})
	week = frappe.get_doc("Cmp Session", {"title": week})
	return {"name": make_registration(week, child, by_code=False).name}


def get_emails() -> dict[str, list[dict[str, str]]]:
	"""{address: the emails that wait for it, the oldest first}, after the work that waited in the background."""
	for job in take_jobs():
		frappe.set_user(job["user"])
		execute_job(**{**job, "is_async": False})
	frappe.set_user("Administrator")
	# A worker of the bench can have taken some. After the wait, the next read has to see what it stored.
	site = frappe.local.site
	while any(name.startswith("campit.") for name in get_jobs(site, key="job_name")[site]):
		time.sleep(0.2)
	frappe.db.rollback()

	queued = frappe.get_all("Email Queue", filters={"creation": (">=", get_start())}, pluck="name")
	addresses = frappe.get_all("Email Queue Recipient", filters={"parent": ("in", queued)}, pluck="recipient")
	return {
		address: [{"subject": email["subject"], "text": email["text"]} for email in get_queued(address)]
		for address in sorted(set(addresses))
	}


def take_jobs() -> list[dict]:
	"""Take what Campit left for the background out of the queues, the oldest first."""
	# A job with an ID of its own stands there twice when one transaction asked for it twice.
	jobs = {job.id: job for name in get_queue_list() for job in get_queue(name).jobs}
	jobs = [
		job
		for job in sorted(jobs.values(), key=lambda job: job.enqueued_at)
		if job.kwargs["site"] == frappe.local.site and job.kwargs["job_name"].startswith("campit.")
	]
	calls = [job.kwargs for job in jobs]
	for job in jobs:
		job.delete()
	return calls


def get_start():
	return frappe.db.get_value("Cmp Session", {"title": OWN_WEEKS}, "creation", order_by="creation asc")


def get_money() -> dict[str, int]:
	"""{what: how many} of all in this season that only a camp with payments has: records of payments, held places
	and amounts.
	"""
	doctypes = frappe.get_all("DocType", filters={"module": "Cmp Money", "issingle": 0}, pluck="name")
	new = {"creation": (">=", get_start())}
	found = {doctype: frappe.db.count(doctype, new) for doctype in (*doctypes, "Integration Request")}

	fields = ["hold_expires_on"] + [
		field.fieldname
		for field in frappe.get_meta("Cmp Registration").fields
		if "campit_paid" in (field.depends_on or "") and field.fieldtype not in no_value_fields
	]
	rows = frappe.get_all("Cmp Registration", filters={"event.title": OWN_WEEKS}, fields=fields)
	found.update({field: sum(bool(row[field]) for row in rows) for field in fields})
	return {what: count for what, count in found.items() if count}


def remove() -> None:
	delete_documents("Cmp Message", {"event.title": OWN_WEEKS})
	flow_groups.remove()
	remove_emails()


def remove_emails() -> None:
	"""Remove what waits for the flow users, and the account that would send it."""
	emails = frappe.get_all("Email Queue Recipient", filters={"recipient": FLOW_ADDRESS}, pluck="parent")
	delete_documents("Email Queue", {"name": ("in", emails)})
	delete_documents("Communication", {"recipients": FLOW_ADDRESS})
	delete_documents("Email Account", {"name": ACCOUNT})
