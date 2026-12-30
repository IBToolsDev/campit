# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The places of a camp week that are held for a church or another group.

While a reservation is Open, `seats.get_taken` counts the places that its campers have not taken yet, and
families join with its code. On the day in Hold Until the daily job closes it, and those places go to the
waitlist and then to everyone.
"""

import re
import secrets
from collections.abc import Iterable

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, getdate, nowdate

from campit.cmp_camp.derived import CHILD
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import refuse
from campit.cmp_camp.recipients import Subject, get_email_problems
from campit.cmp_camp.seats import (
	CANCELLED,
	GROUP,
	HELD,
	PLACES,
	SharedDocument,
	get_taken,
	lock_session,
	lock_sessions,
	promote_waitlist,
)
from campit.cmp_money.amounts import GROUP_PAYS
from campit.payment_mode import is_paid

REQUESTED, OPEN, CLOSED = "Requested", "Open", "Closed"
# Without 0 and O, and without 1 and I, which look the same on paper.
CODE_SIGNS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
DAYS_BEFORE_CAMP = 14
HOUR = 60 * 60
# The families of a church can all open its link on the Wi-Fi of the church.
CODES_IN_AN_HOUR = 300
# For a wrong code and for a closed group, because the words must not tell a guesser which one it is.
NO_OPEN_GROUP = N_("No open group has this code. Ask your group leader, or go on without the code.")


class CmpGroupReservation(SharedDocument):
	def onload(self):
		# For the office alone, as on a registration.
		if self.leader and frappe.has_permission(self.doctype, "write", doc=self):
			self.set_onload("email_problems", get_email_problems([Subject(self.leader, None)]))

	def before_insert(self):
		self.join_code = make_join_code()

	def take_locks(self):
		lock_sessions([self.event])

	def validate(self):
		if self.leader and frappe.db.get_value("Cmp Person", self.leader, "life_stage") == CHILD:
			frappe.throw(_("A group leader must be an adult, because they see who comes."))
		if self.travels_together and not self.leader:
			self.travels_together = 0
			frappe.msgprint(
				_("Travels Together is off now, because it is the group leader who takes the campers home.")
			)
		session = lock_session(self.event)
		self.title = get_title(self.organization, session.title)
		self.check_release_day(session)
		if is_paid():
			self.refuse_another_payer()
		if self.status == OPEN:
			self.check_places(session)

	def on_update(self):
		if self.has_value_changed("status") or self.has_value_changed("spots_held"):
			promote_waitlist(self.event)
		if self.leader and self.status == OPEN and not frappe.flags.campit_sample:
			if self.has_value_changed("status") or self.has_value_changed("leader"):
				frappe.enqueue("campit.groups.send_join_link", enqueue_after_commit=True, group=self.name)

	def refuse_another_payer(self):
		"""Who pays was decided for each camper when they joined, so it stays once one has."""
		before = self.get_doc_before_save()
		if not before:
			return
		is_other_payer = self.has_value_changed("payer")
		is_other_sponsor = before.payer == GROUP_PAYS and self.has_value_changed("organization")
		if not (is_other_payer or is_other_sponsor):
			return
		joined = {"group_reservation": self.name, "status": ("!=", CANCELLED)}
		if frappe.db.get_value("Cmp Registration", joined, "name", for_update=True):
			frappe.throw(
				_(
					"Campers have joined this group, so who pays for it stays. Camp Finance can set a sponsor on each registration."
				)
			)

	def check_release_day(self, session: Document):
		first_day = getdate(session.start_date)
		if not self.release_on:
			usual = getdate(add_days(first_day, -DAYS_BEFORE_CAMP))
			self.release_on = usual if usual > getdate() else first_day
		if getdate(self.release_on) > first_day:
			frappe.throw(_("Hold Until cannot be after the first day of the camp week."))
		if (
			self.status == OPEN
			and getdate(self.release_on) <= getdate()
			and (self.has_value_changed("status") or self.has_value_changed("release_on"))
		):
			frappe.throw(_("Choose a later day for Hold Until, or the group closes at once."))

	def check_places(self, session: Document):
		"""Refuse to hold more places than are free. Fewer than now is always right."""
		taken = get_taken([session], for_update=True)[session.name]
		used, held = taken[GROUP, self.name], taken[HELD, self.name]
		if not session.capacity or cint(self.spots_held) - used <= held:
			return
		most = max(session.capacity - taken[PLACES] + held + used, 0)
		if cint(self.spots_held) > most:
			refuse(
				_("There is room for {0} places. Hold fewer, or raise the Capacity of the camp week.").format(
					most
				)
			)

	@property
	def spots_used(self) -> int:
		"""The campers of the group who have a place."""
		if self.is_new():
			return 0
		session = frappe.get_cached_doc("Cmp Session", self.event)
		return get_taken([session])[self.event][GROUP, self.name]


def make_join_code() -> str:
	return "".join(secrets.choice(CODE_SIGNS) for _number in range(CODE_LENGTH))


@rate_limit(limit=CODES_IN_AN_HOUR, seconds=HOUR, user_based=True)
def find_open_group(join_code: str, for_update: bool = False) -> frappe._dict | None:
	"""{name, event, join_code, organization, organization_name, travels_together} of the open reservation that has
	*join_code*.

	None for a wrong code and for a closed group. Every way to try a code counts for one limit. *for_update* is
	for an order, under `seats.lock_sessions`.
	"""
	filters = {"join_code": re.sub(r"[\s-]", "", join_code).upper(), "status": OPEN}
	fields = ["name", "event", "join_code", "organization", "travels_together"]
	group = frappe.db.get_value("Cmp Group Reservation", filters, fields, as_dict=True, for_update=for_update)
	if group:
		name = frappe.db.get_value("Cmp Organization", group.organization, "organization_name")
		group.organization_name = name
	return group


def get_groups_that_travel(names: Iterable[str]) -> dict[str, str]:
	"""{reservation: the name of its organization} of those in *names* that come and go together with their leader."""
	filters = {
		"name": ("in", list(names)),
		"status": ("!=", CANCELLED),
		"travels_together": 1,
		"leader": ("is", "set"),
	}
	fields = ["name", "organization.organization_name as organization_name"]
	return dict(frappe.get_all("Cmp Group Reservation", filters=filters, fields=fields, as_list=True))


def get_led_groups(person: str | None) -> list[str]:
	"""The reservations of which *person* is the leader, until their camp week is over, the next one first."""
	if not person:
		return []
	filters = {"leader": person, "status": ("!=", CANCELLED), "event.end_date": (">=", nowdate())}
	return frappe.get_all(
		"Cmp Group Reservation", filters=filters, order_by="event.start_date, name", pluck="name"
	)


def lock_group(name: str) -> Document:
	"""The reservation *name* as it is stored now, locked after its camp week until the end of the request."""
	lock_session(frappe.db.get_value("Cmp Group Reservation", name, "event"))
	return frappe.get_doc("Cmp Group Reservation", name, for_update=True)


def close_due_groups() -> None:
	"""Every day: close the reservations whose day has come, which gives their places to the waitlist."""
	due = {"status": OPEN, "release_on": ("<=", nowdate())}
	for name in frappe.get_all("Cmp Group Reservation", filters=due, pluck="name", order_by="name"):
		try:
			lock_group(name).update({"status": CLOSED}).save(ignore_permissions=True)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(f"Campit group reservation {name}")


def get_title(organization: str, session_title: str) -> str:
	return f"{frappe.db.get_value('Cmp Organization', organization, 'organization_name')}, {session_title}"


def refresh_titles(**filters: str) -> None:
	"""After a new name of an organization or a camp week: the titles of the reservations that *filters* find."""
	fields = ["name", "organization", "event.title as session_title"]
	for group in frappe.get_all("Cmp Group Reservation", filters=filters, fields=fields):
		title = get_title(group.organization, group.session_title)
		frappe.db.set_value("Cmp Group Reservation", group.name, "title", title, update_modified=False)
