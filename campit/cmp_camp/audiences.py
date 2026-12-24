# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

import frappe
from dateutil.relativedelta import relativedelta
from frappe.utils import flt, getdate

from campit.cmp_camp.derived import get_year_start
from campit.cmp_camp.household import get_account_readers
from campit.cmp_camp.recipients import Subject
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_money.account import HOUSEHOLD as HOUSEHOLD_DOCTYPE
from campit.cmp_money.account import get_balance, get_balances
from campit.payment_mode import is_paid

SESSION, GROUP = "Session", "Group Reservation"
HOUSEHOLD, SEASON = "One Household", "Everyone This Season"
# Who sees the account of each household that has something to pay, or of one of them.
UNPAID = "Unpaid Balance"
# Less than this is not worth an email.
LEAST_OWED = 1
# The field that says which one.
AUDIENCE_FIELDS = {SESSION: "event", GROUP: "group_reservation", HOUSEHOLD: "household", UNPAID: "household"}
# Without its field, the audience is everyone of its kind.
MAY_BE_EVERY = (UNPAID,)


def get_subjects(send_to: str, name: str | None) -> list[Subject]:
	"""Whom *send_to* means, for the session, group or household *name*. Of the registrations only the confirmed
	ones: nobody else comes.
	"""
	if send_to == UNPAID:
		return [Subject(person, household) for household, person, _owed in get_owing(name)]
	if send_to == HOUSEHOLD:
		return [Subject(None, name)]
	if send_to == SESSION:
		return get_registered({"event": name})
	if send_to == GROUP:
		leader = frappe.db.get_value("Cmp Group Reservation", name, "leader")
		return [*([Subject(leader, None)] if leader else []), *get_registered({"group_reservation": name})]

	start = get_year_start(frappe.get_cached_doc("Cmp Settings").season_start_month, getdate())
	end = start + relativedelta(years=1, days=-1)
	sessions = frappe.get_all("Cmp Session", filters={"start_date": ("between", [start, end])}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_owing(household: str | None) -> list[tuple[str, str, float]]:
	"""(household, adult, what it still has to pay) for *household*, or else for every one that owes."""
	if not is_paid():
		return []
	if household:
		balances = {household: get_balance(HOUSEHOLD_DOCTYPE, household)}
	else:
		balances = get_balances(HOUSEHOLD_DOCTYPE)
	return [
		(name, adult, flt(balance.balance))
		for name, balance in balances.items()
		if balance.balance >= LEAST_OWED
		for adult in get_account_readers(name)
	]


def get_registered(filters: dict) -> list[Subject]:
	rows = frappe.get_all(
		"Cmp Registration",
		filters={**filters, "status": CONFIRMED},
		fields=["attendee", "household"],
		order_by="attendee_name, name",
	)
	return [Subject(row.attendee, row.household) for row in rows]
