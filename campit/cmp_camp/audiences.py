# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

from datetime import datetime

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from campit.cmp_camp.delivery import EMAIL_CHANNEL
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.household import get_account_readers, members, speaks_for_themselves
from campit.cmp_camp.on_site import get_on_site
from campit.cmp_camp.pickup import get_restricted_children
from campit.cmp_camp.readiness import get_all_items, get_rows, is_to_fill_in
from campit.cmp_camp.recipients import Subject, get_children, get_grown_children, get_subject
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_camp.stays import get_beginnings
from campit.cmp_money.account import HOUSEHOLD as HOUSEHOLD_DOCTYPE
from campit.cmp_money.account import get_balance, get_balances
from campit.payment_mode import is_paid

SESSION, STAFF, CABIN, GROUP = "Session", "Staff of a Session", "Cabin", "Group Reservation"
HOUSEHOLD, SEASON = "One Household", "Everyone This Season"
MISSING_FORMS = "Missing Forms"
# Everyone at camp now, whatever their camp week, but the adult staff.
AT_CAMP = "On Site"
# Who sees the account of each household that has something to pay, or of one of them.
UNPAID = "Unpaid Balance"
# How the `send_key` of a reminder about money begins.
BALANCE_KEY = "balance-"
# Less than this is not worth an email.
LEAST_OWED = 1
# The fields that say which one.
AUDIENCE_FIELDS = {
	SESSION: ("event",),
	STAFF: ("event",),
	CABIN: ("event", "cabin"),
	GROUP: ("group_reservation",),
	HOUSEHOLD: ("household",),
	MISSING_FORMS: ("event",),
	UNPAID: ("household",),
}
# Session means the campers, and the staff have an audience of their own.
OF_A_SESSION = {SESSION: {"is_staff": 0}, STAFF: {"is_staff": 1}}
# Without its field, the audience is everyone of its kind.
MAY_BE_EVERY = (MISSING_FORMS, UNPAID)
# How many days before the first missing form is due the camp starts to ask for it.
REMIND_DAYS = 28


def get_subjects(send_to: str, name: str | None = None, cabin: str | None = None) -> list[Subject]:
	"""Whom *send_to* means, for the session, group or household *name*, and for the *cabin* of a session. Of the
	registrations only the confirmed ones: nobody else comes.
	"""
	if send_to == UNPAID:
		return [Subject(person, household) for household, person, _owed in get_owing(name)]
	if send_to == HOUSEHOLD:
		return [Subject(None, name)]
	if send_to in OF_A_SESSION:
		return get_registered({"event": name, **OF_A_SESSION[send_to]})
	if send_to == CABIN:
		return get_registered({"event": name, "cabin": cabin, "is_staff": 0})
	if send_to == AT_CAMP:
		return get_at_camp()
	if send_to == MISSING_FORMS:
		return get_unready(name)
	if send_to == GROUP:
		leader = frappe.db.get_value("Cmp Group Reservation", name, "leader")
		campers = get_registered({"group_reservation": name})
		# A leader whom a pickup restriction keeps from one of the campers hears nothing about the group.
		is_kept = leader and not get_restricted_children(leader).isdisjoint(
			camper.person for camper in campers
		)
		return [*([Subject(leader, None)] if leader and not is_kept else []), *campers]

	if send_to != SEASON:
		raise NotImplementedError(send_to)
	season = ("between", get_season(getdate()))
	sessions = frappe.get_all("Cmp Session", filters={"start_date": season}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_at_camp(before: datetime | None = None) -> list[Subject]:
	"""Everyone who is at camp now, and with *before* only who is here since that moment or longer. Without a household,
	so that the guardians in each home of a child read it. The adult staff are there and hear it themselves.
	"""
	rows = get_on_site()
	if before:
		began = get_beginnings(rows)
		rows = [row for row in rows if began[row.person] <= before]
	staff = {row.person for row in rows if row.is_staff}
	children = get_children(list(staff))
	adults = (staff - children) | set(get_grown_children(children))
	return [Subject(row.person, None, bool(row.is_staff)) for row in rows if row.person not in adults]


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
		fields=["attendee", "household", "is_staff"],
		order_by="attendee_name, name",
	)
	return [get_subject(row) for row in rows]


def get_unready(session: str | None) -> list[Subject]:
	"""Those who still have something to do for the camp week *session*. Without it, for each camp week that has not
	started, once the first thing is due in REMIND_DAYS and without those of `get_told_today`.
	"""
	filters = {"event": session} if session else {"event.start_date": (">", nowdate())}
	rows = get_rows({**filters, "status": CONFIRMED})
	told = set() if session else get_told_today()
	items = get_all_items(rows)
	last_day = getdate(add_days(nowdate(), REMIND_DAYS))
	unready = []
	for row in rows:
		# What opens nowhere is not to do yet.
		days = [item["due_on"] for item in items[row.name] if is_to_fill_in(item) and item["opens"]]
		if days and (session or (min(days) <= last_day and get_family_key(row) not in told)):
			unready.append(get_subject(row))
	return unready


def get_told_today() -> set[tuple[str, str]]:
	"""The `get_family_key` of each registration whose family got an email today beside which a reminder is too much: a
	confirmation, a change, a message of the office to Missing Forms, or a reminder about money, which has a day and
	so goes first. Not any other message of the office: one that goes out each Monday would hold the reminder back
	for ever.
	"""
	filters = {
		"parenttype": "Communication",
		"link_doctype": ("in", ("Cmp Registration", "Cmp Message")),
		"creation": (">=", nowdate()),
	}
	links = frappe.get_all("Communication Link", filters=filters, pluck="link_name", distinct=True)
	asked = {
		"name": ("in", links),
		"channel": EMAIL_CHANNEL,
		"send_to": MISSING_FORMS,
		"event": ("is", "set"),
	}
	sessions = frappe.get_all("Cmp Message", filters=asked, pluck="event")
	billed = {"send_key": ("like", f"{BALANCE_KEY}%"), "creation": (">=", nowdate())}
	households = frappe.get_all("Cmp Message", filters=billed, pluck="household")
	rows = [*get_rows({"name": ("in", links)}), *get_rows({"event": ("in", sessions)})]
	for household in households:
		readers = get_account_readers(household)
		rows += [
			row
			for row in get_rows({"household": household})
			if not reads_alone(row) or row.attendee in readers
		]
	return {get_family_key(row) for row in rows}


def was_asked_for_forms_today(household: str) -> bool:
	"""True when someone of *household* got a message to Missing Forms today, from the office or the weekly one."""
	copies = {
		"reference_doctype": "Cmp Person",
		"reference_name": ("in", members(household)),
		"creation": (">=", nowdate()),
	}
	copies = frappe.get_all("Communication", filters=copies, pluck="name")
	links = {"parenttype": "Communication", "parent": ("in", copies), "link_doctype": "Cmp Message"}
	messages = frappe.get_all("Communication Link", filters=links, pluck="link_name", distinct=True)
	return bool(frappe.db.exists("Cmp Message", {"name": ("in", messages), "send_to": MISSING_FORMS}))


def get_family_key(registration: frappe._dict) -> tuple[str, str]:
	"""Who reads about *registration*, and the camp week. Brothers and sisters have the same readers."""
	household = None if reads_alone(registration) else registration.household
	return household or registration.attendee, registration.event


def reads_alone(registration: frappe._dict) -> bool:
	"""True for an adult on the staff, about whose place the family hears nothing."""
	return bool(registration.is_staff) and speaks_for_themselves(registration.attendee)
