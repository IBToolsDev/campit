# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The places of a camp week: how many there are, who holds one, and who gets the next free one.

Who holds a place: a registration that is Confirmed, or Pending while no payment hold of it has run out. A
Waitlisted or Cancelled one holds none.

What it takes: one place of the camp week, one of its selection, one for girls or for boys where the camp week
counts them, and its extras. Someone in a staff selection takes only a place of that selection, because staff
are not campers. A camper of unknown gender takes no girls' or boys' place until the office knows it.

An open group reservation holds places of the camp week too: those that its campers have not taken yet. Only its
own campers get one of them. It holds no place of a selection, a gender or an extra, because the camp does not
know yet who comes.

How two orders for the last place stay apart: each change takes `lock_sessions` first, and then counts with
locking reads. A plain read would answer from before the wait. The order of the locks is the line of all orders,
sessions by name, cabins, group reservations, the household or the organization that pays, registrations,
payments.
"""

import random
import time
from collections import Counter
from collections.abc import Callable, Iterable
from functools import wraps

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime, nowdate

PENDING, CONFIRMED, WAITLISTED, CANCELLED = "Pending", "Confirmed", "Waitlisted", "Cancelled"
# Why a registration is Cancelled, when the camp did not take it.
DECLINED = N_("Declined by the camp")
GENDERS = ("Female", "Male")
# The families' pages say "Few left" from here on.
FEW_LEFT = 5
# What a registration takes, as the key of a count: this, or (kind, name) such as ("selection", "Camper").
PLACES = "places"
SELECTION, GENDER, ITEM = "selection", "gender", "item"
# By group reservation: the places that its campers have, and those that it still holds for others.
GROUP, HELD = "group", "held"

# How often a request runs before the user is asked to try again.
ATTEMPTS = 4


def retry_when_busy(function: Callable) -> Callable:
	"""Run *function* again when the database stopped it to let another request finish.

	Each run starts from nothing, so *function* must be all that its request does. When it runs inside of another
	such function, only that one starts over.
	"""

	@wraps(function)
	def run(*args, **kwargs):
		if frappe.flags.starts_over:
			return function(*args, **kwargs)
		frappe.flags.starts_over = True
		try:
			return try_often(*args, **kwargs)
		finally:
			frappe.flags.starts_over = False

	def try_often(*args, **kwargs):
		for attempt in range(1, ATTEMPTS + 1):
			try:
				return function(*args, **kwargs)
			except (frappe.QueryDeadlockError, frappe.QueryTimeoutError) as error:
				frappe.db.rollback()
				frappe.clear_messages()
				# After a timeout the user has waited long enough.
				if attempt == ATTEMPTS or isinstance(error, frappe.QueryTimeoutError):
					frappe.throw(_("Campit is very busy right now. Please try again in a minute."))
				# Not all at the same moment again.
				time.sleep(random.uniform(0, 0.1 * attempt))

	return run


class SharedDocument(Document):
	"""A document that a form, an order and a payment can change at the same moment."""

	def take_locks(self):
		"""What a save locks before Frappe locks the document itself, so that it follows the order of the locks."""

	def save(self, *args, **kwargs) -> Document:
		try:
			self.take_locks()
			return super().save(*args, **kwargs)
		except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
			if frappe.flags.starts_over or self.flags.set_by_code:
				raise
			# A form cannot start over: it holds what the user typed.
			frappe.throw(
				_("Something else changed this at the same moment, so it was not saved. Please try again.")
			)


def lock_orders() -> None:
	"""Let one request at a time change registrations, until it ends.

	It locks one row that all orders share. Without it, the locking counts of two orders for different camp
	weeks lock the same gap of an index, and each then waits for the other to insert there. It costs little:
	Frappe's counter of registration numbers makes the orders wait for each other anyway.
	"""
	frappe.db.get_value("DocType", "Cmp Registration", "name", for_update=True)


def lock_sessions(sessions: Iterable[str]) -> dict[str, Document]:
	"""{name: camp week as it is stored now} with their rows locked until the end of the request.

	A name that does not exist is left out.
	"""
	lock_orders()
	names = frappe.db.get_values(
		"Cmp Session",
		{"name": ("in", sorted(set(sessions)) or [""])},
		"name",
		order_by="name asc",
		for_update=True,
		pluck=True,
	)
	return {name: frappe.get_doc("Cmp Session", name, for_update=True) for name in names}


def lock_session(session: str) -> Document:
	return lock_sessions([session])[session]


def is_staff_selection(session: Document, selection: str | None) -> bool:
	return any(row.is_staff for row in session.selections if row.selection == selection)


def counts_genders(session: Document) -> bool:
	"""True when it matters for a camper of *session* whether they are a girl or a boy."""
	return bool(session.gender in GENDERS or session.female_capacity or session.male_capacity)


def get_limits(session: Document) -> dict:
	"""{key: places} of everything in *session* that can run out."""
	limits = {
		PLACES: session.capacity,
		(GENDER, "Female"): session.female_capacity,
		(GENDER, "Male"): session.male_capacity,
		**{(SELECTION, row.selection): row.capacity for row in session.selections},
	}
	limits = {key: cint(places) for key, places in limits.items() if cint(places)}
	# A limited extra of which there is none is not without a limit.
	return limits | {(ITEM, row.item): cint(row.quantity_needed) for row in session.items if row.is_limited}


def get_claims(session: Document, selection: str | None, gender: str | None) -> Counter:
	"""What one registration takes of *session*, without its extras."""
	claims = Counter({(SELECTION, selection): 1})
	if not is_staff_selection(session, selection):
		claims.update({PLACES: 1, (GENDER, gender): 1})
	return claims


def is_full(session: Document, claims: Counter, taken: Counter) -> bool:
	"""True when *claims* do not fit in *session* on top of *taken*."""
	return any(
		claims[key] and taken[key] + claims[key] > places for key, places in get_limits(session).items()
	)


def get_item_refusal(session: Document, items: Counter, taken: Counter) -> str | None:
	"""A sentence about the first extra in *items*, {key: quantity}, of which *session* has too few left."""
	limits = get_limits(session)
	for key, quantity in items.items():
		left = max(limits[key] - taken[key], 0) if key in limits else quantity
		if quantity > left:
			name = key[1]
			return (
				_("Only {0} more of {1} can be added.").format(left, name)
				if left
				else _("There is no more room for {0}.").format(name)
			)
	return None


def holds_place(Registration):
	"""The query condition for the registrations that hold a place."""
	live_hold = Registration.hold_expires_on.isnull() | (Registration.hold_expires_on >= now_datetime())
	return (Registration.status == CONFIRMED) | ((Registration.status == PENDING) & live_hold)


def get_taken(
	sessions: Iterable[Document], exclude: str | None = None, for_update: bool = False
) -> dict[str, Counter]:
	"""{session: what its registrations and its groups take}, without the registration *exclude*.

	*for_update* is for a count under `lock_sessions`.
	"""
	sessions = {session.name: session for session in sessions}
	taken = {name: Counter() for name in sessions}
	if not sessions:
		return taken

	groups = frappe.db.get_values(
		"Cmp Group Reservation",
		{"event": ("in", list(sessions)), "status": "Open"},
		["name", "event", "spots_held"],
		order_by="name asc",
		for_update=for_update,
		as_dict=True,
	)
	Registration = frappe.qb.DocType("Cmp Registration")
	Item = frappe.qb.DocType("Cmp Session Item")
	condition = (
		Registration.event.isin(list(sessions))
		& (Registration.name != (exclude or ""))
		& holds_place(Registration)
	)
	registrations = (
		frappe.qb.from_(Registration)
		.select(
			Registration.event, Registration.attendee, Registration.selection, Registration.group_reservation
		)
		.where(condition)
	)
	items = (
		frappe.qb.from_(Item)
		.join(Registration)
		.on(Registration.name == Item.parent)
		.select(Registration.event, Item.item, Item.my_quantity)
		.where(condition & (Item.parenttype == "Cmp Registration"))
	)
	if for_update:
		registrations, items = registrations.for_update(), items.for_update()

	registrations = registrations.run(as_dict=True)
	campers = {row.attendee for row in registrations if counts_genders(sessions[row.event])}
	genders = get_genders(campers, for_update)
	for row in registrations:
		claims = get_claims(sessions[row.event], row.selection, genders.get(row.attendee))
		taken[row.event] += claims
		if row.group_reservation:
			taken[row.event][GROUP, row.group_reservation] += claims[PLACES]
	for event, item, quantity in items.run():
		taken[event][ITEM, item] += cint(quantity)
	for group in groups:
		held = max(group.spots_held - taken[group.event][GROUP, group.name], 0)
		taken[group.event].update({PLACES: held, (HELD, group.name): held})
	return taken


def get_genders(people: set[str], for_update: bool) -> dict[str, str]:
	if not people:
		return {}
	filters = {"name": ("in", sorted(people))}
	fields = ["name", "gender"]
	return dict(
		frappe.db.get_values("Cmp Person", filters, fields, order_by="name asc", for_update=for_update)
	)


def get_spots(sessions: list[str], group: str | None = None) -> dict[str, frappe._dict]:
	"""{session: what is left of it} for screens: a plain read, so it can be a moment old.

	For a camper of the reservation *group*, the places that it still holds are left too.

	`left` is None without a limit. A selection or a gender never has more left than the camp week, and the
	camp week never more than its selections or its genders together.
	"""
	documents = {name: frappe.get_cached_doc("Cmp Session", name) for name in sessions}
	taken = get_taken(documents.values())
	for counts in taken.values():
		counts[PLACES] -= counts[HELD, group]
	return {name: describe_spots(session, taken[name]) for name, session in documents.items()}


def describe_spots(session: Document, taken: Counter) -> frappe._dict:
	limits = get_limits(session)
	left = {key: max(places - taken[key], 0) for key, places in limits.items()}
	campers = [(SELECTION, row.selection) for row in session.selections if not row.is_staff]
	genders = [(GENDER, name) for name in GENDERS if session.gender in ("Mixed", name)]
	left[PLACES] = get_least(left.get(PLACES), add_up(left, campers), add_up(left, genders))

	def describe(key, *others) -> dict:
		least = get_least(left.get(key), *(left[other] for other in others))
		return {"left": least, "is_full": least == 0}

	return frappe._dict(
		**describe(PLACES),
		is_few=bool(left[PLACES]) and left[PLACES] <= FEW_LEFT,
		selections={
			row.selection: describe((SELECTION, row.selection), *([] if row.is_staff else [PLACES]))
			for row in session.selections
		},
		genders={name: describe((GENDER, name), PLACES) for name in GENDERS if (GENDER, name) in limits},
		items={row.item: describe((ITEM, row.item)) for row in session.items},
	)


def add_up(left: dict, keys: list) -> int | None:
	"""What is left of *keys* together; None when one of them has no limit."""
	return sum(left[key] for key in keys) if keys and all(key in left for key in keys) else None


def get_least(*numbers: int | None) -> int | None:
	"""The smallest of *numbers*. None is no limit."""
	return min((number for number in numbers if number is not None), default=None)


def promote_waitlist(session: str) -> None:
	"""Give the free places of *session* to those who wait the longest and fit. Takes the lock of the session.

	Nobody gets a place in a camp week that has begun.
	"""
	document = lock_session(session)
	if getdate(document.start_date) < getdate():
		return
	waiting = frappe.db.get_values(
		"Cmp Registration",
		{"event": session, "status": WAITLISTED},
		"name",
		order_by="creation asc, name asc",
		for_update=True,
		pluck=True,
	)
	taken = get_taken([document], for_update=True)[session] if waiting else None
	for name in waiting:
		if frappe.get_doc("Cmp Registration", name, for_update=True).promote(document, taken):
			taken = get_taken([document], for_update=True)[session]


def refresh_waitlists() -> None:
	"""Every 5 minutes: end each payment hold that ran out, and give the free places to the waitlists.

	Most places go to the next camper at once. This finds the ones that became free in another way: the office
	raised a capacity or deleted a registration.
	"""
	held = [
		["status", "=", PENDING],
		# Frappe's "<" also finds an empty field, and that registration waits for the office.
		["hold_expires_on", "is", "set"],
		["hold_expires_on", "<", now_datetime()],
	]
	expired = frappe.get_all("Cmp Registration", filters=held, fields=["name", "event"], order_by="name")
	coming = frappe.get_all("Cmp Session", filters={"start_date": (">=", nowdate())}, pluck="name")
	waiting = {"status": WAITLISTED, "event": ("in", coming)}
	waiting = frappe.get_all("Cmp Registration", filters=waiting, pluck="event", distinct=True)
	for session in sorted({*waiting, *(row.event for row in expired)}):
		try:
			lock_session(session)
			for name in [row.name for row in expired if row.event == session]:
				frappe.get_doc("Cmp Registration", name, for_update=True).release_expired_hold()
			promote_waitlist(session)
			frappe.db.commit()
		except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
			# The next run does it.
			frappe.db.rollback()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(f"Campit waitlist of {session}")
