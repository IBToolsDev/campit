# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Depart tab of the staff app: with whom a child leaves camp.

A child leaves only with an adult who stands on their list when the tap arrives (`pickup.get_allowed_adults`), read
under the lock and for each child alone. The app sends the key that the card gave, never a name. Everybody else needs a
Camp Manager with a name and a reason, and the other Camp Managers read that it happened. Whatever is not known keeps
the child here: `Departures.get_values` either says who takes the child, or raises StaysHere.

The answers hold what the staff needs at the gate about someone who must not take a child, and never a name or why.
"""

import hashlib

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.utils import comma_and, cstr, escape_html, format_date, get_fullname, getdate, now_datetime
from frappe.utils.user import get_users_with_role

from campit.cmp_camp import day_codes, stays
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.gate_search import (
	GROUP,
	HOUSEHOLD,
	STAFF,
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
from campit.cmp_camp.on_site import CHECK_IN, get_midnight, get_not_released, get_on_site
from campit.cmp_camp.pickup import (
	find_alike,
	get_active_restrictions,
	get_allowed_adults,
	get_restrictions,
	is_restricted,
)
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.counts import count_medicines, get_people_in_health_center
from campit.cmp_staff.duty import (
	MANAGER_ROLE,
	get_own_restricted_children,
	is_health_center_on,
	refuse_camper,
)
from campit.orders import retry_when_busy
from campit.photos import get_address, send_photo
from campit.sealed import sealed_request

SAFEGUARDING_ROLE = "Camp Safeguarding"


class StaysHere(Exception):
	"""Why somebody does not leave now, for the staff. With *can_override*, this Camp Manager can go on with the name of
	the adult and a reason, and with *asks_again* only after one more question.
	"""

	def __init__(self, why: str, can_override: bool = False, asks_again: bool = False):
		super().__init__(why)
		self.answer = {"why": why, "can_override": can_override, "asks_again": asks_again}


@frappe.whitelist(methods=["GET"])
@sealed_request
def find_departures(search: str | None = None, pass_key: str | None = None, code: str | None = None) -> dict:
	"""The cards for what someone typed or scanned: {cards, has_more, weeks, late, not_released}.

	A card is {kind, key, title, people, adults, leader}. What someone typed can be a day code too. Without a search the
	cards are those of the staff who are here, `weeks` has the number of campers who are, `late` those who should have gone
	home, and `not_released` those whom nobody released on an earlier day of a day camp.
	"""
	weeks = get_gate_weeks()
	departures = Departures(leave_out_cancelled(get_rows(weeks)), weeks)
	rows = departures.rows
	is_landing = not (pass_key or cstr(search).strip() or cstr(code).strip())
	has_more = False
	if pass_key:
		cards = find_pass(rows, pass_key)
	elif is_landing:
		cards = {}
		for row in rows:
			if row.is_staff and departures.is_here(row):
				cards.setdefault(get_key(row), []).append(row)
	else:
		cards, has_more = find_cards(rows, departures.groups, search or "")
		cards = {**find_code(rows, code or search), **cards}
	return {
		"cards": departures.make_cards(cards),
		"has_more": has_more,
		**(departures.get_lists() if is_landing else {"weeks": [], "late": [], "not_released": []}),
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_collector_photo(check_in: str, key: str) -> None:
	"""The photo of an adult who may take the camper of *check_in*, or of who must not, by the *key* on the card."""
	weeks = get_gate_weeks()
	registration = frappe.db.get_value(CHECK_IN, {"name": check_in, "status": ON_SITE}, "registration")
	rows = get_rows(weeks, {"name": registration}) if registration else []
	if not rows:
		refuse_camper()
	departures = Departures(rows, weeks)
	[row] = rows
	photos = {get_photo_key(stop.photo): stop.photo for stop in departures.get_stops(row) if stop.photo}
	photos.update({key: adult.photo for key, adult in departures.get_adults(row).items()})
	send_photo(photos.get(key))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def release(
	check_ins: str | list[str],
	adult: str | dict | None = None,
	override_reason: str | None = None,
	confirmed: bool = False,
) -> dict:
	"""Let each of *check_ins* leave with *adult* who may: {released: [{check_in, name}],
	stopped: [{check_in, name, why, can_override, asks_again}]}.

	*adult* is {key} from the card, {group_reservation} for the leader of a group that travels together, or nothing for
	those who go alone. A Camp Manager can give {name}, with an *override_reason*, for somebody else, also together with
	{group_reservation} for another driver of the bus. *confirmed* answers the second question. Before that nobody
	leaves.
	"""
	names = read_names(check_ins)
	adult = read_adult(adult)
	found = stays.lock_stays(names)
	weeks = get_gate_weeks()
	if len(found) < len(names):
		refuse_camper()
	rows = get_checked_rows(list({stay.registration for stay in found}), weeks)
	rows = {row.name: row for row in rows}
	reason = cstr(override_reason).strip()
	if adult.name:
		check_camp_manager()
		if not reason:
			frappe.throw(_("Write down why."))

	departures = Departures(list(rows.values()), weeks)
	leaving, released, stopped = [], [], []
	for stay in found:
		row = rows[stay.registration]
		answer = {"check_in": stay.name, "name": row.attendee_name}
		try:
			if not departures.is_released(row, stay, adult):
				values = departures.get_values(row, adult, confirmed)
				if adult.name and values:
					values.update(overridden_by=frappe.session.user, override_reason=reason)
				leaving.append((stay, values))
			released.append(answer)
		except StaysHere as stop:
			stopped.append({**answer, **stop.answer})
	# The question is about the adult, so the brothers and sisters wait for the answer too.
	if any(answer["asks_again"] for answer in stopped):
		return {"released": [], "stopped": stopped}

	moment = now_datetime()
	for stay, values in leaving:
		stays.end(stay, moment, **values)
	overridden = [stay.name for stay, values in leaving if values.get("overridden_by")]
	if overridden:
		frappe.enqueue(add_notices, check_ins=overridden, enqueue_after_commit=True, now=frappe.in_test)
	return {"released": released, "stopped": stopped}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def end_stays(check_ins: str | list[str], reason: str) -> None:
	"""End the stays that a day camp left open on an earlier day, all with one *reason*. Nobody knows who came."""
	names = read_names(check_ins)
	found = stays.lock_stays(names)
	weeks = get_gate_weeks()
	if len(found) < len(names):
		refuse_camper()
	rows = get_checked_rows(list({stay.registration for stay in found}), weeks)
	check_camp_manager()
	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Write down why."))
	kept = get_own_restricted_children()
	for row in rows:
		if row.attendee in kept:
			frappe.throw(get_other_manager_words(row.attendee_name))
	for stay in found:
		# A second tap, or a new arrival, has ended it already.
		if stay.status != ON_SITE:
			continue
		if not stays.is_left_open(stay):
			frappe.throw(_("Someone who is still here leaves with an adult. Search for them by name."))
		stays.end(
			stay,
			get_midnight(stay.arrived_on),
			notes=stays.NOT_RECORDED,
			overridden_by=frappe.session.user,
			override_reason=reason,
		)


def read_adult(adult: str | dict | None) -> frappe._dict:
	"""{key, name, group_reservation} of the adult in a tap, each a text or None."""
	adult = frappe.parse_json(adult) or {}
	if not isinstance(adult, dict):
		refuse_camper()
	given = {field: cstr(adult.get(field)).strip() or None for field in ("key", "name", "group_reservation")}
	return frappe._dict(given)


def find_code(rows: list[frappe._dict], code: str) -> dict[tuple, list[frappe._dict]]:
	"""The cards of the households with the day code *code*."""
	cards = {}
	households = day_codes.find_households(code)
	for row in rows:
		if row.household in households and not row.is_staff:
			cards.setdefault(get_key(row), []).append(row)
	return cards


def get_photo_key(photo: str) -> str:
	"""What stands for the *photo* of someone who must not take a child. The app must not learn whose it is."""
	return hashlib.sha256(photo.encode()).hexdigest()[:20]


def add_notices(check_ins: list[str]) -> None:
	"""Background job: tell every other Camp Manager that someone released *check_ins* to an adult who is not on their
	list. When that adult may be one who must not take a child, whoever has the role Camp Safeguarding reads it too.

	Not `pickup.tell_managers`, which says the same thing only once. RQ Job shows a System Manager what a job gets.
	"""
	found = stays.get_stays({"name": ("in", check_ins)})
	names = frappe.get_all(
		"Cmp Person",
		filters={"name": ("in", [stay.person for stay in found])},
		pluck="full_name",
		order_by="full_name",
	)
	roles = [MANAGER_ROLE]
	if any(
		is_restricted(stay.person, None, stay.collected_by_name, None)
		or find_alike(stay.person, None, stay.collected_by_name)
		for stay in found
	):
		roles.append(SAFEGUARDING_ROLE)
	user, children = (
		frappe.bold(escape_html(text))
		for text in (get_fullname(frappe.session.user), comma_and(names, add_quotes=False))
	)
	log = {
		"type": "Alert",
		"title": _("{0} released {1} to an adult who is not on the pickup list.").format(user, children),
		"document_type": CHECK_IN,
		"document_name": found[0].name,
		"from_user": frappe.session.user,
	}
	readers = {reader for role in roles for reader in get_users_with_role(role)} - {frappe.session.user}
	make_notification_logs(frappe._dict(log), sorted(readers))


class Departures:
	"""What decides with whom the people of *rows* leave, read once for all of them."""

	def __init__(self, rows: list[frappe._dict], weeks: list[frappe._dict]):
		self.weeks = {week.name: week for week in weeks}
		self.is_manager = is_camp_manager()
		self.groups = get_groups(rows)
		self.restricted = {row.child for row in get_active_restrictions()}
		self.kept = get_own_restricted_children()
		sessions = list(self.weeks)
		self.here = {row.registration: row for row in get_on_site(sessions)}
		self.left_open = {row.registration: row for row in get_not_released(sessions)}
		self.stays = self.get_stays(rows)
		self.rows = self.get_shown(rows)
		self.has_nurse = is_health_center_on()
		self.adults = {}

	def get_stays(self, rows: list[frappe._dict]) -> dict[str, frappe._dict]:
		"""{registration: the open stay, or the one with which its person left today}."""
		filters = {"registration": ("in", [row.name for row in rows]), "status": ("!=", UNDONE)}
		return {
			stay.registration: stay
			for stay in stays.get_stays(filters)
			if stay.status == ON_SITE
			or (getdate(stay.collected_at) == getdate() and stay.notes not in stays.WITHOUT_ADULT)
		}

	def get_shown(self, rows: list[frappe._dict]) -> list[frappe._dict]:
		"""Those of *rows* who are here or left today, and who should be here and never came: their parents stand at the
		gate too. Somebody with two camp weeks shows with the one that they are here with.
		"""
		seen = {stay.person for stay in self.stays.values()}
		return [
			row
			for row in rows
			if row.name in self.stays or (row.status == CONFIRMED and row.attendee not in seen)
		]

	def is_here(self, row: frappe._dict) -> bool:
		return row.name in self.here

	def is_over(self, row: frappe._dict) -> bool:
		"""True after the last day of the camp week of *row*, when nobody can be checked in any more."""
		return self.weeks[row.event].end_date < getdate()

	def leaves_alone(self, row: frappe._dict) -> bool:
		"""True for an adult, and for a younger staff member without a pickup restriction."""
		return goes_alone(row) or bool(row.is_staff and row.attendee not in self.restricted)

	def get_adults(self, row: frappe._dict) -> dict[str, frappe._dict]:
		"""{key: an adult who may take the child of *row* now}, with the leader of a group that travels together."""
		if self.leaves_alone(row):
			return {}
		if row.name not in self.adults:
			allowed = {}
			for adult in get_allowed_adults(row.attendee):
				if not adult.person or adult.person not in {other.person for other in allowed.values()}:
					allowed[adult.pickup or adult.person] = adult
			group = self.groups.get(row.group_reservation)
			if group and group.travels_together and not is_restricted(row.attendee, group.leader, None, None):
				allowed.setdefault(group.leader, self.get_leader(group))
			self.adults[row.name] = allowed
		return self.adults[row.name]

	def get_leader(self, group: frappe._dict) -> frappe._dict:
		leader = frappe.db.get_value("Cmp Person", group.leader, ["full_name", "photo"], as_dict=True)
		return frappe._dict(
			person=group.leader,
			person_name=leader.full_name,
			relationship=_("Leader of {0}").format(group.organization_name),
			photo=leader.photo,
			notes=None,
			pickup=None,
			group_reservation=group.name,
		)

	def get_stops(self, row: frappe._dict) -> list[frappe._dict]:
		"""What the gate reads about who must not take the child of *row*, whoever stands there."""
		if row.attendee not in self.restricted or self.leaves_alone(row):
			return []
		return get_restrictions(row.attendee)

	def is_released(self, row: frappe._dict, stay: frappe._dict, adult: frappe._dict) -> bool:
		"""True when the same tap has released *stay* already and only its answer got lost. StaysHere when somebody else
		did, or when the row changed in another way.
		"""
		if stay.status == ON_SITE:
			return False
		newest = stays.get_newest_stays([stay.person]).get(stay.person)
		if stay.status != RELEASED or stay.name != newest.name:
			raise StaysHere(get_changed_words())
		if stay.released_by == frappe.session.user and is_same_adult(stay, adult):
			return True
		raise StaysHere(stays.get_end_words(stay))

	def get_values(self, row: frappe._dict, adult: frappe._dict, is_confirmed: bool) -> dict:
		"""Who takes the person of *row*, for the row of their stay. StaysHere when *adult* may not."""
		name = row.attendee_name
		if row.name in self.left_open:
			day = format_date(self.left_open[row.name].arrived_on, "medium")
			words = _("Nobody released {0} on {1}. Check them in for today first.")
			if self.is_over(row):
				words = _(
					"Nobody released {0} on {1}, and the camp week is over. A Camp Manager taps They Went Home."
				)
			raise StaysHere(words.format(name, day))
		if self.leaves_alone(row):
			return {}
		if row.attendee in self.kept:
			raise StaysHere(get_other_manager_words(name))
		if adult.group_reservation:
			return self.get_group_values(row, adult)
		if adult.name:
			return self.get_override_values(row, adult.name, is_confirmed)
		if not adult.key:
			raise StaysHere(_("Choose who takes {0} home.").format(name))
		allowed = self.get_adults(row).get(adult.key)
		if not allowed:
			raise StaysHere(self.get_not_listed_words(name), can_override=self.is_manager)
		return {
			"collected_by_name": allowed.person_name,
			"collected_by": allowed.person,
			"authorized_pickup": allowed.pickup,
			"group_reservation": allowed.group_reservation,
		}

	def get_not_listed_words(self, name: str) -> str:
		if self.is_manager:
			return _("This adult is not on the list of {0}.").format(name)
		return _("This adult is not on the list of {0}. Call the director.").format(name)

	def get_group_values(self, row: frappe._dict, adult: frappe._dict) -> dict:
		"""With the group goes nobody whom somebody must not take: the gate looks at the card of this child alone."""
		group = self.groups.get(row.group_reservation)
		if not group or group.name != adult.group_reservation or not group.travels_together:
			raise StaysHere(_("{0} does not travel with this group.").format(row.attendee_name))
		if row.attendee in self.restricted:
			raise StaysHere(
				_("{0} does not leave with the group. Open their own card.").format(row.attendee_name)
			)
		driver = {"collected_by_name": adult.name} if adult.name else None
		leader = {"collected_by_name": self.get_leader(group).person_name, "collected_by": group.leader}
		return {**(driver or leader), "group_reservation": group.name}

	def get_override_values(self, row: frappe._dict, adult_name: str, is_confirmed: bool) -> dict:
		if is_confirmed:
			why = None
		elif is_restricted(row.attendee, None, adult_name, None):
			why = _("The red note of {0} means someone with this name. Do they leave with this adult?")
		elif find_alike(row.attendee, None, adult_name):
			why = _(
				"The red note of {0} means someone with a name much like this one. Do they leave with this adult?"
			)
		else:
			why = None
		if why:
			raise StaysHere(why.format(row.attendee_name), can_override=True, asks_again=True)
		return {"collected_by_name": adult_name}

	def make_cards(self, cards: dict[tuple, list[frappe._dict]]) -> list[dict]:
		"""*cards* for the app. Of the adults, each says for whom: the `adults` of a camper hold their keys."""
		shown = [row for rows in cards.values() for row in rows]
		self.medicines = count_medicines([row.name for row in shown]) if self.has_nurse else {}
		self.with_nurse = get_people_in_health_center(list(self.weeks)) if self.has_nurse else set()
		made = make_cards(cards, self.groups, self.describe)
		for card, ((kind, name), rows) in zip(made, cards.items(), strict=True):
			adults = {}
			for row, person in zip(rows, card["people"], strict=True):
				# With the group, a camper leaves without a look at their own list.
				if kind != GROUP and person["check_in"] and not person["left"] and not person["is_left_open"]:
					person["adults"] = list(self.get_adults(row))
					for key, adult in self.get_adults(row).items():
						adults.setdefault(key, describe_adult(key, adult, person["check_in"]))
			card["adults"] = list(adults.values())
			card["leader"] = self.get_leader(self.groups[name]).person_name if kind == GROUP else None
		return made

	def describe(self, row: frappe._dict) -> dict:
		"""What the card says about the person of *row*."""
		stay = self.stays.get(row.name)
		is_open = bool(stay and stay.status == ON_SITE)
		group = self.groups.get(row.group_reservation)
		return {
			**describe(row),
			"check_in": stay.name if stay else None,
			"since": stay.arrived_on if stay else None,
			"is_late": bool(is_open and self.is_here(row) and self.here[row.name].is_overdue),
			"is_left_open": row.name in self.left_open,
			"is_over": self.is_over(row),
			"left": None if is_open or not stay else describe_end(stay),
			"can_undo": bool(stay) and not is_open and self.can_undo(stay),
			"goes_alone": self.leaves_alone(row),
			"stops": [
				{
					"description": stop.description,
					"photo": get_collector_address(stay.name, get_photo_key(stop.photo), stop.photo)
					if stop.photo
					else None,
				}
				for stop in (self.get_stops(row) if is_open else [])
			],
			"travels_with": group.organization_name if group and group.travels_together else None,
			"nurse": self.get_nurse_words(row) if is_open else [],
			"adults": [],
		}

	def can_undo(self, stay: frappe._dict) -> bool:
		if stay.person in self.kept:
			return False
		newest = stays.get_newest_stays([stay.person]).get(stay.person)
		return not stays.get_undo_refusal(stay, newest, self.is_manager)

	def get_nurse_words(self, row: frappe._dict) -> list[str]:
		"""What has to happen at the nurse's before *row* leaves, with the number of medicines and nothing about them."""
		if not self.has_nurse:
			return []
		words = [_("Please ask the nurse first")] if row.attendee in self.with_nurse else []
		is_last_day = self.weeks[row.event].end_date <= getdate()
		if is_last_day:
			one, many = (
				_("Please get 1 medicine from the nurse"),
				_("Please get {0} medicines from the nurse"),
			)
		else:
			one, many = _("1 medicine is with the nurse"), _("{0} medicines are with the nurse")
		medicines = count_words(self.medicines[row.name]["with_nurse"], one, many)
		return [*words, medicines] if medicines else words

	def get_lists(self) -> dict:
		"""What Depart shows before someone searches: {weeks, late, not_released}."""
		campers = [row for row in self.rows if not row.is_staff]
		here = [row for row in campers if self.is_here(row)]
		return {
			"weeks": [
				{"name": week.name, "title": week.title, "here": sum(row.event == week.name for row in here)}
				for week in self.weeks.values()
			],
			"late": [self.list_stay(row, self.here) for row in here if self.here[row.name].is_overdue],
			"not_released": [
				self.list_stay(row, self.left_open) for row in self.rows if row.name in self.left_open
			],
		}

	def list_stay(self, row: frappe._dict, found: dict[str, frappe._dict]) -> dict:
		return {
			"check_in": found[row.name].check_in,
			"name": row.attendee_name,
			"cabin": row.cabin,
			"session_title": row.session_title,
			"since": found[row.name].arrived_on,
		}


def is_same_adult(stay: frappe._dict, adult: frappe._dict) -> bool:
	"""True when *stay* says that its person left as a tap with *adult* would store it."""
	if not stay.collected_by_name:
		return stay.notes not in stays.WITHOUT_ADULT
	if adult.name:
		return adult.name == stay.collected_by_name and bool(stay.overridden_by)
	if adult.group_reservation:
		return adult.group_reservation == stay.group_reservation
	return bool(adult.key) and adult.key in (stay.authorized_pickup, stay.collected_by)


def describe_adult(key: str, adult: frappe._dict, check_in: str) -> dict:
	return {
		"key": key,
		"name": adult.person_name,
		"relationship": _(adult.relationship) if adult.relationship else None,
		"notes": adult.notes,
		"photo": get_collector_address(check_in, key, adult.photo),
	}


def get_collector_address(check_in: str, key: str, photo: str | None) -> str | None:
	return get_address("campit.depart.get_collector_photo", photo, check_in=check_in, key=key)


def describe_end(stay: frappe._dict) -> dict:
	"""When someone left, with whom, and who released them."""
	return {
		"at": stay.collected_at,
		"with": stay.collected_by_name,
		"by": get_fullname(stay.released_by),
	}
