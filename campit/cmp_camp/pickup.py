# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may collect a child, and who must not.

What shows a child to a family asks `get_restricted_children`, and what hands a child over asks
`get_allowed_adults`. The words for everyone stay the same: nothing tells a family that there is a restriction.

When the camp places someone on the staff of a camp week to which a child comes whom they must not collect, only the
Camp Managers read it (`report_meetings`): no registration, email or page tells about it.

A restriction counts while Valid Until is empty or not over. It means the Restricted Person and everyone else
with that name, because families type names and someone can be in Campit twice. `namesake` is the one person who
the office said is somebody else. A phone number counts only for a name that a family typed, because a couple
often shares one. A name that is only written much like it keeps nobody away, but the Camp Managers look at it.
"""

import re
import unicodedata
from collections.abc import Iterable

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.model.document import Document
from frappe.utils import comma_and, escape_html, get_fullname, getdate, nowdate
from frappe.utils.user import get_users_with_role

from campit.cmp_camp.derived import ADULT, CHILD, get_renewal_day
from campit.cmp_camp.seats import CANCELLED, retry_when_busy

RESTRICTION, PICKUP = "Cmp Pickup Restriction", "Cmp Authorized Pickup"
# A shorter number reaches nobody, and says too little about whose it is.
SHORTEST_PHONE = 7
# These roles show someone each camper, or let them hand one over.
WATCHED_ROLES = {"Camp Manager", "Camp Health", "Camp Safeguarding", "Camp Gate"}


def get_restricted_children(person: str | None, name: str | None = None) -> set[str]:
	"""The children from whom an active restriction keeps *person*, or whoever has the *name* of a user."""
	restrictions = get_active_restrictions()
	if not restrictions:
		return set()
	names = get_names(get_details([person]).get(person), name)
	return {row.child for row in restrictions if is_meant(row, person, names)}


def get_all_restricted_children(people: Iterable[str]) -> dict[str, set[str]]:
	"""{person: the children from whom an active restriction keeps them}."""
	kept = {person: set() for person in people}
	restrictions = get_active_restrictions()
	details = get_details(kept) if restrictions else {}
	for person in details.values():
		names = get_names(person)
		kept[person.name] = {row.child for row in restrictions if is_meant(row, person.name, names)}
	return kept


def is_kept_from(person: str, **registrations: str) -> bool:
	"""True when an active restriction keeps *person* from a camper of the *registrations*, such as those with an
	`order_key`. What these cost together says that the camper is there.
	"""
	kept = get_restricted_children(person)
	campers = {**registrations, "attendee": ("in", list(kept))}
	return bool(kept and frappe.db.exists("Cmp Registration", campers))


def is_restricted(child: str, person: str | None, name: str | None, phone: str | None) -> bool:
	"""True when *person*, or whoever a family wrote down as *name* and *phone*, must not collect *child*."""
	return bool(find_restrictions(child, person, name, phone))


def find_restrictions(child: str, person: str | None, name: str | None, phone: str | None) -> list[str]:
	"""The active restrictions of *child* that mean *person*, *name* or *phone*."""
	restrictions = get_active_restrictions(child)
	if not restrictions:
		return []
	names = get_names(get_details([person]).get(person), name)
	return [row.name for row in restrictions if is_meant(row, person, names, phone)]


def get_restrictions(child: str) -> list[frappe._dict]:
	"""What the staff at the gate reads about those who must not collect *child*. Never a name or a reason."""
	return [
		frappe._dict(description=row.description or _("Call the director."), photo=row.photo)
		for row in get_active_restrictions(child)
	]


def get_allowed_adults(child: str) -> list[frappe._dict]:
	"""Who may take *child* home: the Adults of each household of the child, and those whom the households named.

	Each has person, person_name, relationship, phone, photo and notes, and `pickup` names the Cmp Authorized
	Pickup of someone from outside the household.
	"""
	homes = get_homes(child)
	filters = {"parenttype": "Cmp Household", "parent": ("in", homes), "household_role": ADULT}
	adults = frappe.get_all("Cmp Household Member", filters=filters, order_by="parent, idx", pluck="member")
	details = get_details(adults)
	allowed = [
		frappe._dict(
			person=adult,
			person_name=details[adult].full_name,
			relationship=None,
			phone=details[adult].primary_phone,
			photo=details[adult].photo,
			notes=None,
			pickup=None,
		)
		for adult in dict.fromkeys(adults)
		if not is_restricted(child, adult, None, None)
	]
	return allowed + [
		row
		for row in frappe.get_all(
			PICKUP,
			filters=[["family", "in", homes]],
			or_filters=[["valid_until", "is", "not set"], ["valid_until", ">=", nowdate()]],
			fields=[
				"name as pickup",
				"person",
				"person_name",
				"relationship",
				"phone",
				"photo",
				"notes",
				"camper",
			],
			order_by="person_name, name",
		)
		if row.pop("camper") in (None, "", child)
		and not is_restricted(child, row.person, row.person_name, row.phone)
	]


def is_confirmed(household: str, start_date) -> bool:
	"""True when a guardian confirmed the pickup list of *household* for the season of a camp week from *start_date*."""
	day = frappe.db.get_value("Cmp Household", household, "pickup_confirmed_on")
	return bool(day) and getdate(day) >= get_renewal_day(start_date)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def receive_on_paper(household: str, received_on: str) -> None:
	"""Note that a guardian confirmed the pickup list of *household* on paper. An older paper changes nothing."""
	frappe.only_for("Camp Manager")
	day = getdate(received_on)
	if day > getdate():
		frappe.throw(_("Received On is in the future."))
	doc = frappe.get_doc("Cmp Household", household, for_update=True)
	if not doc.pickup_confirmed_on or doc.pickup_confirmed_on < day:
		doc.pickup_confirmed_on = day
		doc.save()


def refuse_second_record(person: Document, household: set[str]) -> None:
	"""Refuse the child *person* whom a family adds or renames when a restriction protects a child with this name and
	birth date who is not in *household*, the people of the user: nothing would protect the second one. It does not
	matter who asks.

	When only two of the first name, the last name and the birth date agree, the Camp Managers get a notice.
	"""
	restrictions = [row for row in get_active_restrictions() if row.child not in household]
	children = get_details(row.child for row in restrictions)
	for row in restrictions:
		child = children[row.child]
		is_born_then = child.birth_date and getdate(child.birth_date) == getdate(person.birth_date)
		if is_born_then and get_names(child) & get_names(person):
			# The refusal takes back what this request stores, so a job writes the notice. It gets no name: every
			# System Manager reads what a job was given.
			frappe.enqueue(report_refusal, restriction=row.name, now=frappe.in_test)
			frappe.throw(_("We can't add this child here. Please call the camp."))
		same = [
			is_born_then,
			*(is_same_name(child[part], person.get(part)) for part in ("first_name", "last_name")),
		]
		if len([part for part in same if part]) > 1:
			name = " ".join(part for part in (person.first_name, person.last_name) if part)
			sentence = _("{0} added {1} to their household. Look whether this is {2}.")
			tell_managers(row.name, sentence, get_fullname(frappe.session.user), name, child.full_name)


def report_refusal(restriction: str) -> None:
	"""A job: tell the Camp Managers that the user wanted the child of *restriction* in another household."""
	child = frappe.db.get_value(RESTRICTION, restriction, "child_name")
	sentence = _("{0} tried to add {1} to another household.")
	tell_managers(restriction, sentence, get_fullname(frappe.session.user), child)


def report_second_records(person: str) -> None:
	"""Tell the Camp Managers when *person* and someone else have one birth date and a name in common, and a
	restriction protects one of the two. The office can add such a child, or a family before the restriction.
	"""
	restrictions = get_active_restrictions()
	one = get_details([person])[person] if restrictions else None
	if not one or not one.birth_date:
		return
	same_day = {"birth_date": one.birth_date, "name": ("!=", person)}
	for other in get_details(frappe.get_all("Cmp Person", filters=same_day, pluck="name")).values():
		if not get_names(one) & get_names(other):
			continue
		for row in restrictions:
			if row.child in (person, other.name):
				second = other if row.child == person else one
				sentence = _(
					"{0} is probably in Campit twice, as {1} and {2}. The pickup restriction protects only {1}. If they are one child, merge {2} into {1}."
				)
				tell_managers(row.name, sentence, second.full_name, row.child, second.name)


def find_clashes(household: str) -> list[frappe._dict]:
	"""Who in *household* must not collect a child in it: {restriction, person, person_name, child, child_name}."""
	filters = {"parenttype": "Cmp Household", "parent": household}
	members = frappe.get_all("Cmp Household Member", filters=filters, order_by="idx", pluck="member")
	restrictions = [row for row in get_active_restrictions() if row.child in members]
	people = get_details(members) if restrictions else {}
	return [
		frappe._dict(
			restriction=row.name,
			person=person,
			person_name=people[person].full_name,
			child=row.child,
			child_name=people[row.child].full_name,
		)
		for row in restrictions
		for person in members
		if is_meant(row, person, get_names(people[person]))
	]


def report_clashes(household: str, people: set[str]) -> None:
	"""Tell the Camp Managers when one of *people* who came into *household* brings a child and who must not
	collect them together.
	"""
	for clash in find_clashes(household):
		if not people.isdisjoint((clash.person, clash.child)):
			sentence = _(
				"{0} must not collect {1}, and they are in one household. Open the pickup restriction and choose who leaves."
			)
			tell_managers(clash.restriction, sentence, clash.person_name, clash.child_name)


def report_pickup(pickup: frappe._dict | Document, children: Iterable[str]) -> None:
	"""Tell the Camp Managers when a family lists someone who must not collect one of *children*, or somebody with
	a name much like theirs.
	"""
	names = get_details(children)
	for child in children:
		child_name = names[child].full_name
		for restriction in find_restrictions(child, pickup.person, pickup.person_name, pickup.phone):
			sentence = _(
				"{0} is on the pickup list of {1} and must not collect them. The camp leaves them out."
			)
			tell_managers(restriction, sentence, pickup.person_name, child_name)
		for row in find_alike(child, pickup.person, pickup.person_name, pickup.phone):
			sentence = _(
				"{0} is on the pickup list of {1}. Look whether this is {2}, who must not collect them."
			)
			tell_managers(row.name, sentence, pickup.person_name, child_name, row.restricted_name)


def find_meetings(someone: str, sessions: Iterable[str], as_staff: bool = False) -> list[frappe._dict]:
	"""Whom *someone* meets in the camp weeks *sessions* against a restriction: one of the two is on the staff there and
	must not collect the other. With *as_staff*, *someone* counts as staff there before the camp has placed them.

	Each is {restriction, restricted_name, person_name, child_name, camp_weeks, is_alike}. With `is_alike`, the name is
	only written much like that of who must not collect the child, so it may be somebody else.
	"""
	restrictions = get_active_restrictions()
	if not restrictions:
		return []
	there = frappe.get_all(
		"Cmp Registration",
		filters={"event": ("in", list(sessions)), "status": ("!=", CANCELLED)},
		or_filters={"is_staff": 1, "attendee": ("in", [row.child for row in restrictions])},
		fields=["attendee", "is_staff", "event", "event.title as title"],
		order_by="event.start_date, name",
	)
	if as_staff:
		titles = {row.event: row.title for row in there}
		there += [
			frappe._dict(attendee=someone, is_staff=1, event=event, title=title)
			for event, title in titles.items()
		]
	people = get_details(row.attendee for row in there)
	meetings = {}
	for restriction in restrictions:
		for child in there:
			if child.attendee != restriction.child:
				continue
			for staff in there:
				if not (
					staff.is_staff
					and staff.event == child.event
					and someone in (staff.attendee, child.attendee)
				):
					continue
				person = people[staff.attendee]
				is_sure = is_meant(restriction, person.name, get_names(person))
				if is_sure or is_alike(restriction, person.name, person.full_name):
					meeting = frappe._dict(
						restriction=restriction.name,
						restricted_name=restriction.restricted_name,
						person_name=person.full_name,
						child_name=people[child.attendee].full_name,
						is_alike=not is_sure,
						titles={},
					)
					meeting = meetings.setdefault((restriction.name, person.name), meeting)
					meeting.titles[child.event] = child.title
	for meeting in meetings.values():
		meeting.camp_weeks = comma_and(list(meeting.pop("titles").values()), add_quotes=False)
	return list(meetings.values())


def report_meetings(someone: str, sessions: Iterable[str]) -> None:
	"""Tell the Camp Managers about each of `find_meetings`, after *someone* was registered or got a restriction."""
	for meeting in find_meetings(someone, sessions):
		sentence = _("{0} is on the staff of {1} and must not collect {2}, who comes there too.")
		names = [meeting.person_name, meeting.camp_weeks, meeting.child_name]
		if meeting.is_alike:
			sentence = _(
				"{0} is on the staff of {1}, and {2} comes there too. Look whether this is {3}, who must not collect them."
			)
			names.append(meeting.restricted_name)
		tell_managers(meeting.restriction, sentence, *names)


def report_alike_adults(child: str) -> None:
	"""Tell the Camp Managers which adults at home with *child* have a name much like the one that the office typed
	into a restriction: they may be the person, and it does not mean them.
	"""
	for adult in get_adults_at_home([child])[child]:
		for row in find_alike(child, adult.name, adult.full_name):
			if not row.restricted_person:
				sentence = _(
					"{0} is an adult in a household of {1}. If this is {2}, open the pickup restriction and choose them as the Restricted Person."
				)
				child_name = get_details([child])[child].full_name
				tell_managers(row.name, sentence, adult.full_name, child_name, row.restricted_name)


def find_alike(
	child: str, person: str | None, name: str | None, phone: str | None = None
) -> list[frappe._dict]:
	"""The active restrictions of *child* that do not mean *person*, *name* or *phone*, but someone whose name is
	written much like *name*.
	"""
	meant = find_restrictions(child, person, name, phone)
	return [
		row for row in get_active_restrictions(child) if row.name not in meant and is_alike(row, person, name)
	]


def report_new_role(user: Document, method: str | None = None) -> None:
	"""on_update of a User: tell the Camp Managers when someone who must not collect a child gets one of
	WATCHED_ROLES, or an account with one is turned on again.
	"""
	before = user.get_doc_before_save()
	old = {row.role for row in before.roles} if before and before.enabled else set()
	if user.enabled and WATCHED_ROLES & {row.role for row in user.roles} - old:
		report_workers(user=user.name)


def report_workers(child: str | None = None, user: str | None = None) -> None:
	"""Tell the Camp Managers about each user with one of WATCHED_ROLES who must not collect *child*, or any child.
	With *user*, only this one counts.
	"""
	restrictions = get_active_restrictions(child)
	if not restrictions:
		return
	filters = {"role": ("in", WATCHED_ROLES), "parenttype": "User", **({"parent": user} if user else {})}
	workers = frappe.get_all("Has Role", filters=filters, pluck="parent", distinct=True)
	filters = {"name": ("in", workers), "enabled": 1}
	names = dict(frappe.get_all("User", filters=filters, fields=["name", "full_name"], as_list=True))
	filters = {"user": ("in", list(names))}
	people = dict(frappe.get_all("Cmp Person", filters=filters, fields=["user", "name"], as_list=True))
	details = get_details(people.values())
	for worker, name in names.items():
		person = people.get(worker)
		for row in restrictions:
			if is_meant(row, person, get_names(details.get(person), name)):
				sentence = _(
					"{0} must not collect {1}, and works in Campit. Decide whether they should keep this access."
				)
				tell_managers(row.name, sentence, name, get_details([row.child])[row.child].full_name)


def keep_restricted(before: Document, after: Document) -> None:
	"""When *before* got another name, or was merged into *after*: a restriction that meant them by their name goes
	on meaning them. Nobody gets back to a child with a new name.
	"""
	homes = set(get_homes(after.name))
	for row in get_active_restrictions():
		if (
			row.namesake == after.name
			or not is_meant(row, before.name, get_names(before))
			or is_meant(row, after.name, get_names(after))
		):
			continue
		sentence = _("{0} has the new name {1}. Look whether the pickup restriction of {2} means them.")
		child = get_details([row.child])[row.child].full_name
		tell_managers(row.name, sentence, before.full_name, after.full_name, child)
		# Elsewhere it can be anybody with this name.
		if not homes.isdisjoint(get_homes(row.child)):
			restriction = frappe.get_doc(RESTRICTION, row.name)
			if restriction.restricted_person:
				restriction = frappe.copy_doc(restriction)
			restriction.restricted_person = after.name
			restriction.save(ignore_permissions=True)


def tell_managers(restriction: str, sentence: str, *names: str) -> None:
	"""Put *sentence* with *names* into the notifications of the Camp Managers, with a link to *restriction* and
	never as an email, and only once. A Camp Manager who caused it reads it at once.

	Not in a job of Frappe, which would show the names to every System Manager.
	"""
	title = sentence.format(*(frappe.bold(escape_html(name)) for name in names))
	if frappe.has_permission(RESTRICTION, "read"):
		frappe.msgprint(title, indicator="orange")
	notice = {
		"type": "Alert",
		"title": title,
		"document_type": RESTRICTION,
		"document_name": restriction,
		"from_user": frappe.session.user,
		"dedupe_on": ["title", "document_name"],
	}
	make_notification_logs(frappe._dict(notice), get_users_with_role("Camp Manager"))


def get_active_restrictions(child: str | None = None) -> list[frappe._dict]:
	"""The restrictions that count today, of *child* or of all, each with the `names` of whom it means, and their
	`phones` and `emails`: those of the Restricted Person, and of the adults at home with the child who have the name.

	The caller must not pass on more than whether there is one, or what `get_restrictions` gives.
	"""
	rows = frappe.get_all(
		RESTRICTION,
		filters={"child": child} if child else {},
		or_filters=[["valid_until", "is", "not set"], ["valid_until", ">=", nowdate()]],
		fields=[
			"name",
			"child",
			"restricted_person",
			"restricted_name",
			"namesake",
			"description",
			"photo",
		],
		order_by="creation",
	)
	if not rows:
		return []
	people = get_details(row.restricted_person for row in rows if row.restricted_person)
	adults = get_adults_at_home({row.child for row in rows})
	for row in rows:
		person = people.get(row.restricted_person)
		row.names = get_names(person, row.restricted_name)
		row.spellings = [row.restricted_name]
		if person:
			row.spellings += [person.full_name, f"{person.nickname or ''} {person.last_name}"]
			row.photo = row.photo or person.photo
		meant = [adult for adult in adults[row.child] if is_meant(row, adult.name, get_names(adult))]
		meant += [person] if person else []
		row.phones = {one.primary_phone for one in meant if one.primary_phone}
		row.emails = {one.primary_email for one in meant if one.primary_email}
	return rows


def is_meant(row: frappe._dict, person: str | None, names: set[str], phone: str | None = None) -> bool:
	"""True when the restriction *row* means *person*, or someone with one of *names* or with *phone*."""
	if person and person == row.restricted_person:
		return True
	if person and person in (row.child, row.namesake):
		return False
	return bool(names & row.names) or (
		bool(phone) and any(is_same_phone(phone, other) for other in row.phones)
	)


def is_alike(row: frappe._dict, person: str | None, name: str | None) -> bool:
	"""True when *name* is written much like that of whom the restriction *row* means, and may be the same person."""
	if person and person in (row.child, row.namesake):
		return False
	return any(is_name_alike(name, spelling) for spelling in row.spellings)


def get_details(people: Iterable[str]) -> dict[str, frappe._dict]:
	fields = [
		"name",
		"first_name",
		"middle_name",
		"last_name",
		"nickname",
		"full_name",
		"birth_date",
		"primary_phone",
		"primary_email",
		"photo",
	]
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", list(people))}, fields=fields)
	return {row.name: row for row in rows}


def get_homes(child: str) -> list[str]:
	filters = {"parenttype": "Cmp Household", "member": child}
	return frappe.get_all("Cmp Household Member", filters=filters, pluck="parent", order_by="creation, name")


def get_adults_at_home(children: Iterable[str]) -> dict[str, list[frappe._dict]]:
	"""{child: the adults in each household of the child}, the Other Adults too."""
	found = {child: [] for child in children}
	Child, Adult = (frappe.qb.DocType("Cmp Household Member", alias=name) for name in ("child", "adult"))
	rows = (
		frappe.qb.from_(Child)
		.join(Adult)
		.on((Adult.parent == Child.parent) & (Adult.member != Child.member))
		.select(Child.member.as_("child"), Adult.member.as_("adult"))
		.distinct()
		.where(Child.parenttype.eq("Cmp Household") & Adult.parenttype.eq("Cmp Household"))
		.where(Child.member.isin(list(found)) & Adult.household_role.ne(CHILD))
		.orderby(Adult.member)
		.run(as_dict=True)
	)
	details = get_details(row.adult for row in rows)
	for row in rows:
		found[row.child].append(details[row.adult])
	return found


def get_names(person: frappe._dict | Document | None, *typed: str | None) -> set[str]:
	"""The ways in which a family writes the name of *person*, and the names that someone *typed*, to compare them."""
	names = [(name,) for name in typed]
	if person:
		first, middle, last = person.first_name, person.middle_name, person.last_name
		names += [(first, last), (last, first), (first, middle, last)]
		# Without a nickname this would be the last name alone, and mean the whole family.
		names += [(person.nickname, last)] if person.nickname else []
	return {key for parts in names if (key := "".join(get_name_key(part) for part in parts))}


def get_name_key(name: str | None) -> str:
	"""*name* without regard to case, spaces, hyphens and accents."""
	letters = unicodedata.normalize("NFKD", (name or "").casefold())
	return "".join(
		sign for sign in letters if unicodedata.category(sign)[0] in "LMN" and not unicodedata.combining(sign)
	)


def is_name_alike(one: str | None, other: str | None) -> bool:
	"""True when two names have one word in common and another one that begins the same, such as Dan Smith and
	Mr. Daniel M. Smith.
	"""
	words = [
		{key for word in re.split(r"[\s.,-]+", name or "") if len(key := get_name_key(word)) > 1}
		for name in (one, other)
	]
	beginnings = [{word[:3] for word in found} for found in words]
	return bool(words[0] & words[1]) and len(beginnings[0] & beginnings[1]) > 1


def is_same_name(one: str | None, other: str | None) -> bool:
	return bool(get_name_key(one)) and get_name_key(one) == get_name_key(other)


def is_same_phone(one: str | None, other: str | None) -> bool:
	"""True for one number, also when only one of the two has the code of the country or the area."""
	keys = [get_digits(phone).lstrip("0") for phone in (one, other)]
	short, long = sorted(keys, key=len)
	return len(short) >= SHORTEST_PHONE and long.endswith(short)


def check_phone(phone: str | None) -> None:
	"""Refuse a *phone* number about a child that nobody can call."""
	if phone and len(get_digits(phone)) < SHORTEST_PHONE:
		sentence = _("{0} is too short. A phone number has at least {1} digits, such as +1 555 010 0199.")
		frappe.throw(sentence.format(escape_html(phone), SHORTEST_PHONE), frappe.InvalidPhoneNumberError)


def get_digits(phone: str | None) -> str:
	return "".join(sign for sign in phone or "" if sign.isdecimal())
