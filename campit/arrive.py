# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Arrive tab of the staff app: who may come in now, and what the gate reads about them.

The gate learns what is missing and that the nurse waits, and never a medicine, an answer of a form, a restriction or
which staff check someone lacks. A Camp Manager lets someone in against `Arrivals.get_stop` with a reason, and what is
missing stays missing. Where the camp takes money, only a Camp Manager reads what a household still owes, and it stops
nobody. The rules of a stay are in campit/cmp_camp/stays.py.
"""

from collections.abc import Collection
from datetime import datetime

import frappe
from frappe import _
from frappe.utils import (
	add_to_date,
	cstr,
	escape_html,
	format_date,
	format_datetime,
	format_time,
	get_datetime,
	getdate,
	now_datetime,
)

from campit.cmp_camp import day_codes, stays
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, UNDONE
from campit.cmp_camp.gate_search import (
	HOUSEHOLD,
	check_camp_manager,
	count_words,
	describe,
	find_cards,
	find_pass,
	get_changed_words,
	get_checked_rows,
	get_gate_weeks,
	get_groups,
	get_key,
	get_other_manager_words,
	get_rows,
	goes_alone,
	is_camp_manager,
	leave_out_cancelled,
	make_cards,
	read_names,
)
from campit.cmp_camp.on_site import CHECK_IN, get_last_days, is_day_session
from campit.cmp_camp.readiness import FORM, HEALTH_FORM, PICKUP, get_all_items
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CONFIRMED, PENDING, WAITLISTED
from campit.cmp_health.counts import count_medicines
from campit.cmp_money import account
from campit.cmp_money.amounts import format_money, round_money
from campit.cmp_money.doctype.cmp_payment.cmp_payment import ONLINE
from campit.cmp_staff.clearance import get_cleared
from campit.cmp_staff.duty import (
	can_see,
	get_own_restricted_children,
	is_health_center_on,
	refuse_camper,
)
from campit.orders import check_key, retry_when_busy
from campit.payment_mode import is_paid, require_paid
from campit.sealed import sealed_request

# What the gate may read of the items of readiness.py. Never that a staff check is missing, and nothing about money.
KINDS = (FORM, HEALTH_FORM, PICKUP)


@frappe.whitelist(methods=["GET"])
@sealed_request
def find_arrivals(search: str | None = None, pass_key: str | None = None) -> dict:
	"""The cards for what someone typed or scanned: {cards, has_more, weeks}.

	A card is {kind, key, title, people, code}, with the day code of the household. A Camp Manager also gets the
	`account` of a household that owes money: {household, balance}. Without a search the cards are those of the staff,
	and `weeks` has the number of campers who are still to come today: [{name, title, starts_on, to_come, to_confirm}].
	`starts_on` is there while the first day of the camp week lies ahead, and then nobody is to come yet. `to_confirm`
	counts the campers whom the office has not confirmed.
	"""
	weeks = get_arrival_weeks()
	rows = leave_out_cancelled(get_rows(weeks))
	groups = get_groups(rows)
	cards, has_more, waiting = {}, False, []
	if pass_key:
		cards = find_pass(rows, pass_key)
	elif search and search.strip():
		cards, has_more = find_cards(rows, groups, search)
	else:
		waiting = [
			{
				"name": week.name,
				"title": week.title,
				"starts_on": week.start_date if week.start_date > getdate() else None,
				"to_come": len(get_waiting(week, rows)),
				"to_confirm": sum(
					row.event == week.name and row.status == PENDING and not row.is_staff for row in rows
				),
			}
			for week in weeks
		]
		for row in rows:
			if row.is_staff and row.status == CONFIRMED:
				cards.setdefault(get_key(row), []).append(row)
	arrivals = Arrivals([row for people in cards.values() for row in people], weeks)
	households = [name for kind, name in cards if kind == HOUSEHOLD]
	codes, accounts = day_codes.get_day_codes(households), get_card_accounts(households)
	answer = []
	for card in make_cards(cards, groups, arrivals.describe):
		household = card["key"].removeprefix(f"{HOUSEHOLD}:")
		answer.append({**card, "code": codes.get(household), **accounts.get(household, {})})
	return {
		"cards": answer,
		"has_more": has_more,
		"weeks": waiting,
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_not_here_yet(session: str) -> list[dict]:
	"""The campers of the camp week *session* who are still to come, by name: {registration, name, cabin}.

	In a camp week with nights that is everyone who never came, on each of its days, so that the gate can tick a list on
	paper afterwards. At a day camp it is everyone who did not come today.
	"""
	week = next((week for week in get_arrival_weeks() if week.name == session), None)
	if not week:
		refuse_camper()
	return [
		{"registration": row.name, "name": row.attendee_name, "cabin": row.cabin}
		for row in get_waiting(week, get_rows([week]))
	]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def check_in(registrations: str | list[str], client_key: str, override_reason: str | None = None) -> dict:
	"""Check in each of *registrations* whom nothing stops: {arrived: [{registration, check_in, name, code}],
	stopped: [{registration, name, why, can_override}]}.

	With *override_reason* a Camp Manager goes on with those who have `can_override`. A second tap has the same
	*client_key* and changes nothing.
	"""
	names = read_names(registrations)
	check_key(client_key)
	stays.lock_registrations(names)
	weeks = get_arrival_weeks()
	rows = get_checked_rows(names, weeks)
	reason = cstr(override_reason).strip()
	if reason:
		check_camp_manager()

	arrivals = Arrivals(rows, weeks)
	keys = {f"{client_key}-{row.name}": row.name for row in rows}
	before = {keys[stay.client_key]: stay for stay in stays.get_stays({"client_key": ("in", list(keys))})}
	arrived, stopped = [], []
	for row in rows:
		stay = before.get(row.name)
		if not stay:
			stop = arrivals.get_stop(row)
		elif stay.status == ON_SITE:
			stop = None
		else:
			stop = frappe._dict(why=get_changed_words(), can_override=False)
		if stop and not (stop.can_override and reason):
			stopped.append({"registration": row.name, "name": row.attendee_name, **stop})
			continue
		if not stay:
			values = {"client_key": f"{client_key}-{row.name}", "security_code": arrivals.get_code(row)}
			if stop:
				values.update(arrival_overridden_by=frappe.session.user, arrival_override_reason=reason)
			stay = stays.begin(row, **values)
			# The same tap can have a second camp week of this person.
			arrivals.open_stays.update(get_open_stays([row]))
		arrived.append(
			{
				"registration": row.name,
				"check_in": stay.name,
				"name": row.attendee_name,
				"code": stay.security_code,
			}
		)
	return {"arrived": arrived, "stopped": stopped}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def confirm_place(registration: str) -> None:
	"""Say yes to a registration that waits for the office, while the family stands at the gate. Sends messages.

	A second tap, or a yes that came from the office in the meantime, changes nothing.
	"""
	stays.lock_registrations([registration])
	(row,) = get_checked_rows([registration], get_arrival_weeks())
	check_camp_manager()
	if row.status != CONFIRMED:
		frappe.get_doc("Cmp Registration", registration).approve()


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def record_payment(
	household: str,
	amount: float,
	payment_method: str,
	seen_balance: float,
	transaction_reference: str | None = None,
) -> None:
	"""Record the money that a *household* on a card brought to the gate. Camp Manager. Sends the receipt.

	*seen_balance* is what the card said that it owes. A second tap, or a second gate, finds another balance and stores
	nothing, because a payment can't be taken back.
	"""
	account.lock_account(account.HOUSEHOLD, household)
	weeks = get_arrival_weeks()
	check_camp_manager()
	require_paid()
	if not get_rows(weeks, {"household": household, "is_staff": 0}):
		refuse_camper()
	balance = account.get_balance(account.HOUSEHOLD, household, for_update=True).balance
	if not balance or round_money(seen_balance) != balance:
		frappe.throw(
			_("This changed in the meantime. Still to pay now: {0}. This tap stored nothing.").format(
				format_money(balance)
			)
		)
	payment = {"household": household, "amount": amount, "payment_method": payment_method}
	reference = cstr(transaction_reference).strip() or None
	frappe.get_doc({"doctype": "Cmp Payment", **payment, "transaction_reference": reference}).insert()


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def undo(check_in: str, reason: str, status: str | None = None) -> None:
	"""Take back the last tap on *check_in*, with a *reason*: the release when it is Released, else the arrival.

	*status* is what the screen showed. When the row has another one by now, a second tap must not undo a second thing.
	"""
	rows = stays.lock_stays([check_in])
	weeks = {week.name for week in get_gate_weeks()}
	if not rows or rows[0].event not in weeks or not can_see(rows[0].person):
		refuse_camper()
	[stay] = rows
	if stay.person in get_own_restricted_children():
		frappe.throw(get_other_manager_words(frappe.db.get_value("Cmp Person", stay.person, "full_name")))
	if status and stay.status != status:
		if stay.status == UNDONE or status != ON_SITE:
			return
		frappe.throw(get_changed_words())
	if stay.status != UNDONE:
		stays.undo(stay, reason, is_camp_manager())


def get_arrival_weeks() -> list[frappe._dict]:
	"""The camp weeks of the gate that are not over. One that is over stays there only for those who leave."""
	return [week for week in get_gate_weeks() if week.end_date >= getdate()]


def get_card_accounts(households: Collection[str]) -> dict[str, dict]:
	"""{household: {"account": {household, balance, card_since}}} of those that owe money. Nothing for a gate volunteer.
	`card_since` is when the family began to pay by card in the last hour, when that money has not come yet.
	"""
	if not (is_paid() and is_camp_manager()):
		return {}
	balances = account.get_balances(account.HOUSEHOLD, names=households)
	card_since = get_card_payments(households)
	return {
		name: {"account": {"household": name, "balance": money.balance, "card_since": card_since.get(name)}}
		for name, money in balances.items()
		if money.balance
	}


def get_card_payments(households: Collection[str]) -> dict[str, datetime]:
	filters = {
		"household": ("in", list(households)),
		"payment_method": ONLINE,
		"status": PENDING,
		"creation": (">=", add_to_date(now_datetime(), hours=-1)),
	}
	rows = frappe.get_all(
		"Cmp Payment", filters=filters, fields=["household", "creation"], order_by="creation asc"
	)
	return {row.household: get_datetime(row.creation) for row in rows}


def get_waiting(week: frappe._dict, rows: list[frappe._dict]) -> list[frappe._dict]:
	"""Of *rows*, the campers whom the gate still waits for in *week* today."""
	if week.start_date > getdate():
		return []
	campers = [row for row in rows if row.event == week.name and row.status == CONFIRMED and not row.is_staff]
	last_days = get_last_days([row.name for row in campers])
	first_day = getdate() if is_day_session(week) else week.start_date
	open_stays = get_open_stays(campers)
	return [
		row
		for row in campers
		if not (last_days.get(row.name) and last_days[row.name] >= first_day)
		and (row.attendee not in open_stays or stays.can_move_on(open_stays[row.attendee]))
	]


def get_open_stays(rows: list[frappe._dict]) -> dict[str, frappe._dict]:
	"""{person: their open stay}, in whatever camp week."""
	filters = {"person": ("in", [row.attendee for row in rows]), "status": ON_SITE}
	return {stay.person: stay for stay in stays.get_stays(filters)}


class Arrivals:
	"""What decides whether the people of *rows* may come in now, read once for all of them."""

	def __init__(self, rows: list[frappe._dict], weeks: list[frappe._dict]):
		self.weeks = {week.name: week for week in weeks}
		self.is_manager = is_camp_manager()
		self.items = get_all_items(rows)
		self.cleared = get_cleared(row for row in rows if row.is_staff)
		self.medicines = count_medicines([row.name for row in rows])
		self.has_nurse = is_health_center_on()
		self.open_stays = get_open_stays(rows)
		self.kept = get_own_restricted_children()

	def get_stop(self, row: frappe._dict) -> frappe._dict | None:
		"""Why *row* cannot come in: {why, can_override}, where a Camp Manager can go on with a reason. None for go."""
		if why := self.get_status_words(row) or self.get_here_words(row):
			return frappe._dict(why=why, can_override=False)
		if row.is_staff and not self.cleared[row.name]:
			why = _("The office has to look at this first.")
		elif not row.is_staff and self.weeks[row.event].start_date > getdate():
			first_day = format_date(self.weeks[row.event].start_date, "medium")
			why = _("This camp week starts on {0}.").format(first_day)
		elif any(item["blocks_check_in"] for item in self.get_missing(row)):
			why = _("Something is missing that the camp needs first.")
		else:
			return None
		return frappe._dict(why=why, can_override=self.is_manager)

	def get_status_words(self, row: frappe._dict) -> str | None:
		if row.status == CONFIRMED:
			return None
		if row.status == WAITLISTED:
			return _("On the waitlist. The camp week has no place yet.")
		if row.status != PENDING:
			return _("This registration is cancelled.")
		if row.hold_expires_on and self.is_manager:
			return _("This place waits for the payment.")
		return _("The office has to confirm this place first.")

	def get_here_words(self, row: frappe._dict) -> str | None:
		stay = self.open_stays.get(row.attendee)
		if not stay or stays.is_left_open(stay):
			return None
		if stay.registration != row.name and stays.can_move_on(stay):
			return None
		since = (format_time if getdate(stay.arrived_on) == getdate() else format_datetime)(
			stay.arrived_on, "short"
		)
		if stay.registration == row.name:
			return _("Here already, since {0}.").format(since)
		return _("Here already with {0}, since {1}.").format(stay.session_title, since)

	def get_missing(self, row: frappe._dict) -> list[dict]:
		return [item for item in self.items[row.name] if item["state"] != DONE and item["kind"] in KINDS]

	def get_code(self, row: frappe._dict) -> str | None:
		"""The day code of the household of *row*, for a child at a day camp."""
		if row.is_staff or not row.household or goes_alone(row) or not day_codes.is_on(self.weeks[row.event]):
			return None
		return day_codes.get_day_code(row.household)

	def describe(self, row: frappe._dict) -> dict:
		"""What the card says about *row*."""
		stop = self.get_stop(row) or frappe._dict(why=None, can_override=False)
		stay = self.open_stays.get(row.attendee)
		is_here = bool(stay and self.get_here_words(row))
		missing = self.get_missing(row) if row.status == CONFIRMED else []
		labels = [item["label"] for item in missing if not item["is_confidential"]]
		if any(item["is_confidential"] for item in missing):
			labels.append(_("One more form. Ask the office."))
		return {
			**describe(row),
			"here": self.describe_stay(row, stay) if is_here else None,
			"stays_from": stay.session_title if stay and not is_here and stay.event != row.event else None,
			**stop,
			"can_confirm": row.status == PENDING and not row.hold_expires_on and self.is_manager,
			"missing": labels,
			"nurse": self.get_nurse_words(row),
		}

	def describe_stay(self, row: frappe._dict, stay: frappe._dict) -> dict:
		return {
			"check_in": stay.name,
			"since": stay.arrived_on,
			"other_week": stay.session_title if stay.registration != row.name else None,
			# An open stay is always the newest one.
			"can_undo": row.attendee not in self.kept
			and not stays.get_undo_refusal(stay, stay, self.is_manager),
		}

	def get_nurse_words(self, row: frappe._dict) -> str | None:
		"""Whether this person should go to the nurse first, with the number of medicines and nothing about them."""
		counts = self.medicines[row.name]
		number = counts["to_accept"]
		if not self.has_nurse:
			if goes_alone(row):
				return None
			return count_words(
				number,
				_("1 medicine. Please ask the parent who keeps it."),
				_("{0} medicines. Please ask the parent who keeps them."),
			)
		if number:
			return count_words(
				number,
				_("Please go to the nurse with 1 medicine"),
				_("Please go to the nurse with {0} medicines"),
			)
		return _("Please go to the nurse") if counts["see_nurse"] else None
