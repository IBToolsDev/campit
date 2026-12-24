# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Closing a season: what is still open when its camp weeks are over, and the thank-you to everybody who was there.

Nothing closes here. Each row says where somebody closes it: {what, detail, session, action, link}. What the reader may
not open is not in a row, a number or a sentence, except that the nurse still has something to do, which has no name and
no link. So nobody reads here that everything is closed, only that nothing is left for them.
"""

import json
from datetime import date
from urllib.parse import quote

import frappe
from frappe import _
from frappe.desk.utils import slug
from frappe.utils import format_date, getdate

from campit.cmp_camp import email_templates
from campit.cmp_camp.audiences import SEASON
from campit.cmp_camp.delivery import DRAFT
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.cmp_camp.doctype.cmp_incident.cmp_incident import INCIDENT, OPEN
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import APPLICATION
from campit.cmp_camp.hiring import OPEN_STAGES, RESPONSE
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.seasons import get_closing_season
from campit.cmp_camp.staff import get_staff_registrations
from campit.cmp_health.counts import count_left_with_nurse, count_open_visits
from campit.cmp_money.account import REFUND_DUE, UNPAID
from campit.cmp_staff.duty import is_health_center_on
from campit.orders import insert_once, retry_when_busy
from campit.payment_mode import is_paid
from campit.roles import DESK_ROLES, GATE_ROLE

DEPART = "/camp/staff/depart"
MESSAGE = "Cmp Message"


def get_open_things(season: date) -> list[dict]:
	"""A row for each thing of *season* that is still open, for the signed-in Camp Manager.

	Applications and the gate wait until the last camp week of the season is over: before that they are at work.
	"""
	days = get_season(season)
	weeks = frappe.get_list(
		"Cmp Session",
		filters={"start_date": ("between", days)},
		fields=["name", "end_date"],
		order_by="start_date, title",
		limit=0,
	)
	past = [week.name for week in weeks if week.end_date < getdate()]
	if not past:
		return []
	rows = [*get_stays(past), *get_nurse_rows(past), *get_incidents(past, days), *get_money_rows(past)]
	if len(past) == len(weeks):
		rows += get_applications(days)
		if season == get_closing_season():
			rows += get_gate_rows()
	return rows


def get_stays(weeks: list[str]) -> list[dict]:
	stays = frappe.get_list(
		CHECK_IN,
		filters={"status": ON_SITE, "event": ("in", weeks)},
		fields=["event", "person.full_name as full_name"],
		order_by="arrived_on",
		limit=0,
	)
	return [
		make_row(_("Still at camp"), stay.full_name, _("Release Them in the Camp App"), DEPART, stay.event)
		for stay in stays
	]


def get_nurse_rows(weeks: list[str]) -> list[dict]:
	"""Only how many, because a Camp Manager opens neither a medicine nor a visit."""
	if not is_health_center_on():
		return []
	medicines, visits = count_left_with_nurse(weeks), count_open_visits(weeks)
	rows = []
	for week in weeks:
		if count := medicines[week]:
			sentence = (
				_("1 medicine is still with the nurse")
				if count == 1
				else _("{0} medicines are still with the nurse").format(count)
			)
			rows.append(make_row(_("Medicines"), sentence, _("Ask the nurse"), session=week))
		if count := visits[week]:
			sentence = (
				_("1 health visit is still open")
				if count == 1
				else _("{0} health visits are still open").format(count)
			)
			rows.append(make_row(_("Health visits"), sentence, _("Ask the nurse"), session=week))
	return rows


def get_incidents(weeks: list[str], days: tuple[date, date]) -> list[dict]:
	"""Those that nobody has reviewed, also one without a camp week that happened in the season."""
	fields = ["name", "incident_type", "occurred_on", "event"]
	filters = {"status": OPEN}
	found = [
		*frappe.get_list(
			INCIDENT,
			filters={**filters, "event": ("in", weeks)},
			fields=fields,
			order_by="occurred_on",
			limit=0,
		),
		*frappe.get_list(
			INCIDENT,
			filters={**filters, "event": ("is", "not set"), "occurred_on": ("between", days)},
			fields=fields,
			order_by="occurred_on",
			limit=0,
		),
	]
	return [
		make_row(
			_("Incident"),
			_("{0} on {1}").format(_(incident.incident_type), format_date(incident.occurred_on)),
			_("Review the Incident"),
			get_form_link(INCIDENT, incident.name),
			incident.event,
		)
		for incident in found
	]


def get_money_rows(weeks: list[str]) -> list[dict]:
	"""How many registrations are not paid or wait for money back. The accounts of the families go over all seasons, so
	they would name the deposits for the next one.
	"""
	if not is_paid():
		return []
	rows = []
	for status, one, many in (
		(UNPAID, _("1 registration is not paid in full"), _("{0} registrations are not paid in full")),
		(REFUND_DUE, _("1 registration gets money back"), _("{0} registrations get money back")),
	):
		filters = {"event": ("in", weeks), "payment_status": status}
		if count := len(frappe.get_list("Cmp Registration", filters=filters, pluck="name", limit=0)):
			query = f"payment_status={quote(status)}&event={quote(json.dumps(filters['event']))}"
			rows.append(
				make_row(
					_("Money"),
					one if count == 1 else many.format(count),
					_("Open the List"),
					f"/desk/cmp-registration?{query}",
				)
			)
	return rows


def get_applications(days: tuple[date, date]) -> list[dict]:
	"""Those that wait for an answer. An application names no camp week, and is of the season in which it was sent."""
	applications = frappe.get_list(
		RESPONSE,
		filters={"kind": APPLICATION, "stage": ("in", OPEN_STAGES), "creation": ("between", days)},
		fields=["name", "stage", "person.full_name as full_name"],
		order_by="creation",
		limit=0,
	)
	return [
		make_row(
			_("Application"),
			_("{0}: {1}").format(application.full_name, _(application.stage)),
			_("Open the Application"),
			get_form_link(RESPONSE, application.name),
		)
		for application in applications
	]


def get_gate_rows() -> list[dict]:
	"""Who can still check campers in and out, without another job in the office and without a place on the staff of a
	camp week to come.
	"""
	office = {"role": ("in", (*DESK_ROLES, "System Manager")), "parenttype": "User"}
	gate = {"role": GATE_ROLE, "parenttype": "User"}
	users = set(frappe.get_all("Has Role", filters=gate, pluck="parent")) - set(
		frappe.get_all("Has Role", filters=office, pluck="parent")
	)
	users = frappe.get_all("User", filters={"name": ("in", list(users)), "enabled": 1}, pluck="name")
	if not users:
		# A filter without a name would find everybody without a login.
		return []
	coming = {row.attendee for row in get_staff_registrations({"event.end_date": (">=", getdate())})}
	people = frappe.get_list(
		"Cmp Person",
		filters={"user": ("in", users)},
		fields=["name", "full_name"],
		order_by="full_name",
		limit=0,
	)
	return [
		make_row(
			_("Gate"),
			_("{0} can still check campers in and out").format(person.full_name),
			_("Take the Gate Away"),
			get_form_link("Cmp Person", person.name),
		)
		for person in people
		if person.name not in coming
	]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def write_thank_you(season: str) -> str:
	"""The name of the message that thanks everyone of *season*: a new draft, or the one that somebody made before, sent or
	not. Nothing goes out.
	"""
	frappe.only_for("Camp Manager")
	frappe.has_permission(MESSAGE, "create", throw=True)
	days = get_season(season)
	starts = frappe.get_all("Cmp Session", filters={"start_date": ("between", days)}, pluck="start_date")
	if not starts or max(starts) > getdate():
		frappe.throw(_("Write the thank-you when the last camp week of the season has begun."))

	mine = {"send_key": f"thanks-{days[0]}"}
	if message := frappe.db.get_value(MESSAGE, mine, "name"):
		return message
	subject, text = email_templates.get_template(email_templates.SEASON_THANK_YOU)
	values = {"send_to": SEASON, "season_start": days[0], "purpose": CAMP_UPDATES, "status": DRAFT}
	message = frappe.new_doc(MESSAGE, **values, subject=subject, message=text)
	message.flags.set_by_code = True
	if insert_once(message, mine["send_key"]):
		return message.name
	# Somebody else made it at the same moment. Only a locking read sees it already.
	return frappe.db.get_value(MESSAGE, mine, "name", for_update=True)


def make_row(
	what: str, detail: str, action: str, link: str | None = None, session: str | None = None
) -> dict:
	return {"what": what, "detail": detail, "session": session, "action": action, "link": link}


def get_form_link(doctype: str, name: str) -> str:
	return f"/desk/{slug(doctype)}/{quote(name)}"
