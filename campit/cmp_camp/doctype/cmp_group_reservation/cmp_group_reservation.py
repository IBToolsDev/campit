# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The places of a camp week that are held for a church or another group.

While a reservation is Open, `seats.get_taken` counts the places that its campers have not taken yet, and
families join with its code. On the day in Hold Until the daily job closes it, and those places go to the
waitlist and then to everyone.
"""

import secrets

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, getdate, nowdate

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import refuse
from campit.cmp_camp.seats import (
	GROUP,
	HELD,
	PLACES,
	get_taken,
	lock_session,
	lock_sessions,
	promote_waitlist,
)

REQUESTED, OPEN, CLOSED = "Requested", "Open", "Closed"
# Without 0 and O, and without 1 and I, which look the same on paper.
CODE_SIGNS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
DAYS_BEFORE_CAMP = 14


class CmpGroupReservation(Document):
	def before_insert(self):
		self.join_code = make_join_code()

	def save(self, *args, **kwargs) -> Document:
		# Before Frappe locks the reservation, because an order locks the camp week first.
		lock_sessions([self.event])
		return super().save(*args, **kwargs)

	def validate(self):
		session = lock_session(self.event)
		self.title = get_title(self.organization, session.title)
		self.check_release_day(session)
		if self.status == OPEN:
			self.check_places(session)

	def on_update(self):
		if self.has_value_changed("status") or self.has_value_changed("spots_held"):
			promote_waitlist(self.event)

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
			frappe.log_error(f"CampIT group reservation {name}")


def get_title(organization: str, session_title: str) -> str:
	return f"{frappe.db.get_value('Cmp Organization', organization, 'organization_name')}, {session_title}"


def refresh_titles(**filters: str) -> None:
	"""After a new name of an organization or a camp week: the titles of the reservations that *filters* find."""
	fields = ["name", "organization", "event.title as session_title"]
	for group in frappe.get_all("Cmp Group Reservation", filters=filters, fields=fields):
		title = get_title(group.organization, group.session_title)
		frappe.db.set_value("Cmp Group Reservation", group.name, "title", title, update_modified=False)
