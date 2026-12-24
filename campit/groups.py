# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Group screen of the web app, for the leader of a church group, and the emails with the link to join.

The camp names the leader on the group reservation. A leader reads about the children of other families, so
`get_groups` gives no more than who comes, how each one stands, and the names of the forms that are missing. The
leader of a group that pays also reads what all of it costs together.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, get_url, getdate, nowdate
from markupsafe import Markup

from campit.accounts import DAY, is_email_address
from campit.checkout import is_on_its_way
from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	OPEN,
	get_led_groups,
	lock_group,
)
from campit.cmp_camp.household import get_person
from campit.cmp_camp.pickup import get_restricted_children, is_kept_from
from campit.cmp_camp.placeholders import get_person_values, get_values, render
from campit.cmp_camp.readiness import get_missing_names
from campit.cmp_camp.recipients import Recipient, get_details
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, GROUP, HELD, PENDING, get_taken, lock_orders
from campit.cmp_camp.sending import queue_email, send_email
from campit.cmp_money.account import ORGANIZATION, get_due, get_lines
from campit.cmp_money.amounts import get_paying_organization, round_money
from campit.orders import retry_when_busy
from campit.payment_mode import can_pay_online, is_paid
from campit.public_pages import can_send_email
from campit.public_sessions import get_dates
from campit.sealed import sealed_request

GROUP_PAGE = "/camp/group"
# For all groups of one leader together: more than the families of a large youth group.
INVITATIONS_A_DAY = 100


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_groups() -> list[dict]:
	"""The groups that the signed-in user leads, until their camp week is over."""
	return [describe_group(name) for name in get_led_groups(get_person(frappe.session.user))]


def describe_group(name: str) -> dict:
	group = frappe.get_doc("Cmp Group Reservation", name)
	session = frappe.get_cached_doc("Cmp Session", group.event)
	taken = get_taken([session])[session.name]
	kept = get_restricted_children(group.leader)
	hidden = count_places(name, kept)
	is_open = group.status == OPEN
	money = {}
	# The bill counts everyone of the group, and so tells of a camper whom the list leaves out.
	if is_paid() and get_paying_organization(name) and not is_kept_from(group.leader, group_reservation=name):
		money["account"] = get_group_account(name, group.organization)
	return {
		"name": group.name,
		"organization": frappe.db.get_value("Cmp Organization", group.organization, "organization_name"),
		"session_title": session.title,
		"start_date": str(session.start_date),
		"end_date": str(session.end_date),
		"status": group.status,
		"join_code": group.join_code if is_open else None,
		"release_on": str(group.release_on),
		"spots_held": group.spots_held,
		# The numbers agree with the list, and so do not tell that somebody is missing from it.
		"spots_used": taken[GROUP, name] - hidden,
		"spots_free": taken[HELD, name] + (hidden if is_open else 0),
		"cabin_notes": group.cabin_notes,
		"campers": get_campers(name, kept),
		**money,
	}


def get_group_account(group: str, organization: str, for_update: bool = False) -> dict:
	"""What *organization* pays for the campers of *group*, and never for whom: {total, paid, still_to_pay, due_on,
	is_due_now, can_pay_online, is_on_its_way}.
	"""
	lines = [
		line for line in get_lines(ORGANIZATION, organization, for_update) if line.group_reservation == group
	]
	total = round_money(sum(line.share for line in lines))
	paid = round_money(sum(line.sponsor_paid for line in lines))
	due_on = get_due(ORGANIZATION, organization, for_update).due_on if paid < total else None
	return {
		"total": total,
		"paid": paid,
		"still_to_pay": round_money(total - paid),
		"due_on": str(due_on) if due_on else None,
		"is_due_now": due_on == getdate(),
		"can_pay_online": can_pay_online(),
		"is_on_its_way": is_on_its_way(group_reservation=group),
	}


def count_places(group: str, people: set[str]) -> int:
	"""How many places of *group* the registrations of *people* take."""
	statuses = ("in", (CONFIRMED, PENDING))
	filters = {
		"group_reservation": group,
		"attendee": ("in", list(people)),
		"is_staff": 0,
		"status": statuses,
	}
	return frappe.db.count("Cmp Registration", filters) if people else 0


def get_campers(group: str, kept: set[str]) -> list[dict]:
	"""Who comes with *group*, without its counselors and without those who are *kept* from the leader by a pickup
	restriction. Never more than this: the leader is not their guardian. "All forms" leaves out a confidential one, of
	which the leader hears nothing.
	"""
	fields = ["attendee", "attendee_name", "selection", "status", "forms_status", "missing_items"]
	filters = {"group_reservation": group, "is_staff": 0, "status": ("!=", CANCELLED)}
	rows = frappe.get_all("Cmp Registration", filters=filters, fields=fields, order_by="attendee_name, name")
	return [
		{
			"attendee_name": row.attendee_name,
			"selection": row.selection,
			"status": row.status,
			"has_all_forms": bool(row.forms_status) and not row.missing_items,
			"missing_items": get_missing_names(row.missing_items),
		}
		for row in rows
		if row.attendee not in kept
	]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def hold_fewer(group: str, spots_held: int) -> None:
	"""Give places of *group* back: it holds *spots_held* from now on, and the waitlist gets the others.

	A number that is not smaller than now changes nothing, so a second tap gives back nothing more.
	"""
	reservation = lock_own_group(group)
	if reservation.status != OPEN:
		frappe.throw(_("The camp holds no places for this group any more."))
	if spots_held < reservation.spots_held:
		reservation.spots_held = spots_held
		reservation.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def save_cabin_notes(group: str, cabin_notes: str) -> None:
	reservation = lock_own_group(group)
	reservation.cabin_notes = cabin_notes.strip()
	reservation.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def invite_families(group: str, emails: list[str]) -> None:
	"""Email the link of *group* to the addresses that its leader typed, and to nobody else."""
	check_own_group(group)
	if frappe.db.get_value("Cmp Group Reservation", group, "status") != OPEN:
		frappe.throw(_("Families can no longer join this group."))
	emails = list(dict.fromkeys(email.strip().lower() for email in emails if email.strip()))
	if not emails:
		frappe.throw(_("Enter an email address, such as anna@example.com."))
	if wrong := [email for email in emails if not is_email_address(email)]:
		frappe.throw(_("Please check this address: {0}").format(escape_html(wrong[0])))
	if not can_send_email():
		frappe.throw(_("The camp cannot send emails right now. Please copy the link and send it yourself."))
	count_invitations(len(emails))
	frappe.enqueue(send_join_link, enqueue_after_commit=True, group=group, addresses=emails)


def count_invitations(count: int) -> None:
	"""Refuse *count* more invitations when they are too many for the signed-in user today."""
	key = frappe.cache.make_key(f"campit_invitations:{frappe.session.user}:{nowdate()}")
	total = frappe.cache.incrby(key, count)
	frappe.cache.expire(key, DAY)
	if total > INVITATIONS_A_DAY:
		frappe.cache.decrby(key, count)
		frappe.throw(
			_(
				"You can invite {0} families a day by email. Please send the link yourself to the others."
			).format(INVITATIONS_A_DAY)
		)


def check_own_group(group: str) -> None:
	"""Refuse a *group* that the signed-in user does not lead, in the words for one that does not exist."""
	if group not in get_led_groups(get_person(frappe.session.user)):
		frappe.throw(_("You do not lead this group. Please call the camp."), frappe.PermissionError)


def lock_own_group(group: str) -> Document:
	# First of all, because a read before it could answer from before the wait.
	lock_orders()
	check_own_group(group)
	return lock_group(group)


def send_join_link(group: str, addresses: list[str] | None = None) -> None:
	"""Send Camp Group Join Link to *addresses*, or to the leader of *group* when there are none.

	It runs in the background, after the change that queued it is stored.
	"""
	reservation = frappe.get_doc("Cmp Group Reservation", group)
	if reservation.status != OPEN:
		return
	about = [(reservation.doctype, reservation.name)]
	if addresses is not None:
		subject, message = get_join_email(reservation, get_values({}))
		for address in addresses:
			if not is_globally_unsubscribed(address):
				queue_email(address, subject, message, about[0])
		return

	leader = get_details([reservation.leader]).get(reservation.leader)
	if leader and leader.primary_email and not is_globally_unsubscribed(leader.primary_email):
		names = get_person_values([leader.name])[leader.name]
		subject, message = get_join_email(reservation, names, is_leader=True)
		recipient = Recipient(leader.name, leader.primary_email)
		send_email(recipient, subject, message, about, template=email_templates.JOIN_LINK)


def get_join_email(group: Document, names: dict, is_leader: bool = False) -> tuple[str, str]:
	"""The subject and the message of Camp Group Join Link for someone with *names*."""
	session = frappe.get_cached_doc("Cmp Session", group.event)
	note = _("You lead this group. Send this link to your families, or {0}.")
	page = f'<a href="{get_page_address(GROUP_PAGE)}">{_("invite them and see who comes")}</a>'
	values = {
		**names,
		"organization": frappe.db.get_value("Cmp Organization", group.organization, "organization_name"),
		"camp_week": session.title,
		"dates": get_dates(session.start_date, session.end_date),
		"join_link": get_page_address(f"/camp/join/{group.join_code}"),
		"join_code": group.join_code,
		"leader_note": Markup(f"<p>{note.format(page)}</p>") if is_leader else "",
	}
	subject, message = email_templates.get_template(email_templates.JOIN_LINK)
	return render(subject, values), render(message, values, is_html=True)


def get_page_address(path: str) -> str:
	return get_url(path, allow_header_override=False)
