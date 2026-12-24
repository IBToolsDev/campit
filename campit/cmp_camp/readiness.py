# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What someone still needs before a camp week: the health form, the forms and waivers, the pickup list of a child, the
checks of someone on the staff, and the deposit of a camper when families pay for camp.

`get_items` works it out from what is stored, so it is always right. A registration keeps a summary of it for
lists and groups, `forms_status` and `missing_items`. `doc_events` in hooks.py brings the summary up to date after
each change, and `refresh_open` every night, because a form also runs out without a change. The summary stays as it
is once the camp week is over.

More people read `missing_items` than may know about a confidential form, a staff check or money, so it names none.
"""

from collections.abc import Callable, Iterable
from datetime import date

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp import derived
from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import NOT_REQUIRED
from campit.cmp_camp.household import (
	can_change_household,
	get_account_household,
	get_person,
	signs_for,
)
from campit.cmp_camp.recipients import get_children, get_grown_children
from campit.cmp_camp.required_forms import (
	DONE,
	EXPIRED,
	MISSING,
	get_form_state,
	get_list_key,
	get_needed_forms,
	get_required_forms,
	get_responses,
	get_session,
	is_asked,
	is_over,
)
from campit.cmp_camp.seats import CONFIRMED, is_staff_selection
from campit.cmp_money.account import get_deposit_days
from campit.cmp_staff.clearance import Checks
from campit.payment_mode import is_paid

FORM, HEALTH_FORM, PICKUP, CHECK, DEPOSIT = "Form", "Health Form", "Pickup", "Check", "Deposit"
# What the summary calls an item that has no title, or none that everyone may read. It keeps this in English, because
# each one reads it in their own language.
LABELS = {
	HEALTH_FORM: N_("Health form"),
	PICKUP: N_("Pickup list"),
	CHECK: N_("Staff checks"),
	DEPOSIT: N_("Deposit"),
}
# How many days before camp these are due. A form says it itself.
DUE_DAYS = 14

# Health Form of a camp week.
CHILDREN_ONLY, NOT_NEEDED = "Children Only", "Not Needed"
# Here a parent or somebody else collects the child each day.
DAY_CAMPS = ("Day Camp Week", "Day")

COMPLETE = "Complete"
# What the web app gets of an item.
FAMILY_FIELDS = (
	"key",
	"kind",
	"label",
	"state",
	"form",
	"registration",
	"person",
	"session",
	"session_title",
	"note",
	"due_on",
	"blocks_check_in",
	"opens",
	"opens_on",
)
# A change of one of these changes who needs what, or by when.
RULE_FIELDS = {
	"Cmp Question Set": (
		"title",
		"is_active",
		"needed_for",
		"session_type",
		"event",
		"valid_for",
		"is_confidential",
	),
	"Cmp Session": ("start_date", "end_date", "session_type", "health_form_needed"),
	"Cmp Background Check Type": ("kind", "required_for", "positions", "adults_only", "is_active"),
}
FIELDS = (
	"name",
	"attendee",
	"household",
	"event",
	"selection",
	"is_staff",
	"status",
	"forms_status",
	"missing_items",
)


def get_items(registration: str) -> list[dict]:
	"""What *registration* needs, done or not. Nothing before it is confirmed and nothing after the camp week.

	Each item has its key, kind, label, state, note, due_on, blocks_check_in and is_confidential, the form,
	registration, person, session and session_title that it is about, the newest response, and what it `opens` in
	the web app: form, health, pickup, account, or None while nobody can do it yet. Then `opens_on` is the first day
	for it. A staff check opens nothing, has no day, and its state is one of `clearance.get_check_states`, which only a
	Camp Manager and the person themselves may read.
	"""
	return get_all_items(get_rows({"name": registration}))[registration]


def get_missing(registration: str) -> list[dict]:
	"""What *registration* misses, for people who may know nothing about its money, such as those at the gate. They read
	no label of an item with `is_confidential`, which each staff check has.
	"""
	return [item for item in get_items(registration) if is_to_fill_in(item)]


def is_to_fill_in(item: dict) -> bool:
	"""True while *item* is not done, for all but the deposit. That is no form: the account asks for it."""
	return item["state"] != DONE and item["kind"] != DEPOSIT


def get_all_items(registrations: Iterable[frappe._dict | Document]) -> dict[str, list[dict]]:
	"""{registration: its items}. The database gets as many questions for a thousand registrations as for one."""
	asked = [row for row in registrations if is_asked(row)]
	people = list({row.attendee for row in asked})
	staff = {row.attendee for row in asked if is_staff_selection(get_session(row), row.selection)}
	facts = frappe._dict(
		forms=get_required_forms(),
		responses=get_responses(people),
		# Someone of adult age counts as an adult, also when the household calls them a Child.
		minors=get_children(people) - get_grown_children(people).keys(),
		health_days=get_days("Cmp Health Profile", "person", people, "confirmed_by_family_on"),
		pickup_days=get_days(
			"Cmp Household", "name", {row.household for row in asked}, "pickup_confirmed_on"
		),
		checks=Checks(staff) if staff else None,
		deposit_days=get_deposit_days(row.name for row in asked) if is_paid() else {},
	)
	items = {row.name: [] for row in registrations}
	for row in asked:
		items[row.name] = [item for get_kind in KINDS for item in get_kind(row, facts)]
	return items


def get_days(doctype: str, key: str, names: Iterable[str | None], field: str) -> dict[str, date]:
	rows = frappe.get_all(doctype, filters={key: ("in", list(names))}, fields=[key, field], as_list=True)
	return dict(rows)


def get_family_items(registrations: list[frappe._dict | Document]) -> dict[str, list[dict]]:
	"""{registration: what the signed-in user may know of its items}, for *registrations* that they see.

	They open what they may fill in, and read of the others no more than how far they are. The pickup list is left out
	for someone who may not change it, and the deposit for someone who does not see the account that pays it.
	"""
	own = get_person(frappe.session.user)
	accounts = {get_account_household(own)} - {None}
	opened = {person for person in {row.attendee for row in registrations} if signs_for(person)}
	homes = {
		home for home in {row.household for row in registrations} if home and can_change_household(own, home)
	}
	# Of these two kinds, only the registrations of these households.
	limits = {PICKUP: homes, DEPOSIT: accounts}
	items = get_all_items(registrations)
	return {
		row.name: [
			{
				**{field: item[field] for field in FAMILY_FIELDS},
				# Someone of adult age signs alone, but the account can pay for them.
				**(
					{} if row.attendee in opened or item["kind"] == DEPOSIT else {"opens": None, "note": None}
				),
			}
			for item in items[row.name]
			if item["kind"] not in limits or row.household in limits[item["kind"]]
		]
		for row in registrations
	}


def get_health_items(registration: frappe._dict | Document, facts: frappe._dict) -> list[dict]:
	session = get_session(registration)
	is_child = registration.attendee in facts.minors
	if session.health_form_needed == NOT_NEEDED or (
		session.health_form_needed == CHILDREN_ONLY and not is_child
	):
		return []
	day = facts.health_days.get(registration.attendee)
	return [make_season_item(registration, HEALTH_FORM, "health", day, blocks_check_in=True)]


def get_form_items(registration: frappe._dict | Document, facts: frappe._dict) -> list[dict]:
	health = next((item for item in get_health_items(registration, facts) if item["state"] != DONE), None)
	items = []
	for form in get_needed_forms(registration, facts.forms):
		state = get_form_state(form, registration, facts.responses)
		# Families sign it in the last step of the health form, so it waits with that for the season.
		opens_on = health["opens_on"] if health and form.with_health_form else None
		items.append(
			make_item(
				registration,
				FORM,
				key=get_list_key(form, registration),
				label=form.title,
				state=state.state,
				form=form.name,
				response=state.response,
				note=state.note,
				due_days=form.due_days_before,
				blocks_check_in=bool(form.blocks_check_in),
				is_confidential=bool(form.is_confidential),
				opens="health" if health and form.with_health_form and not opens_on else "form",
				opens_on=opens_on,
			)
		)
	return items


def get_pickup_items(registration: frappe._dict | Document, facts: frappe._dict) -> list[dict]:
	session = get_session(registration)
	if (
		session.session_type not in DAY_CAMPS
		or registration.attendee not in facts.minors
		or is_staff_selection(session, registration.selection)
	):
		return []
	day = facts.pickup_days.get(registration.household)
	return [make_season_item(registration, PICKUP, "pickup", day)]


def get_check_items(registration: frappe._dict | Document, facts: frappe._dict) -> list[dict]:
	"""Each check that a staff member needs for the camp week, and each result that keeps them from every position."""
	session = get_session(registration)
	if not is_staff_selection(session, registration.selection):
		return []
	return [
		make_item(
			registration,
			CHECK,
			key=f"check {row.check_type}",
			label=row.check_type,
			state=row.state,
			due_on=None,
			opens=None,
			blocks_check_in=True,
			is_confidential=True,
		)
		for row in facts.checks.get_states(registration.attendee, registration.selection, session.end_date)
	]


def get_deposit_items(registration: frappe._dict | Document, facts: frappe._dict) -> list[dict]:
	if registration.name not in facts.deposit_days:
		return []
	day = facts.deposit_days[registration.name]
	return [
		make_item(
			registration,
			DEPOSIT,
			key=f"deposit {registration.name}",
			label=_(LABELS[DEPOSIT]),
			state=MISSING if day else DONE,
			opens="account",
			due_on=day,
		)
	]


# In the order in which a family reads them. A new kind is one more function here, and its name in LABELS.
KINDS: tuple[Callable, ...] = (
	get_health_items,
	get_form_items,
	get_pickup_items,
	get_check_items,
	get_deposit_items,
)


def make_season_item(
	registration: frappe._dict | Document, kind: str, opens: str, day: date | None, **values
) -> dict:
	"""An item that a family confirms once in each season, the last time on *day*."""
	renewal_day = get_renewal_day(get_session(registration).start_date)
	is_done = day and getdate(day) >= renewal_day
	return make_item(
		registration,
		kind,
		key=opens,
		label=_(LABELS[kind]),
		state=DONE if is_done else EXPIRED if day else MISSING,
		opens=opens,
		# For a camp week of a later season nobody can confirm it yet.
		opens_on=renewal_day if renewal_day > getdate() else None,
		**values,
	)


def make_item(
	registration: frappe._dict | Document,
	kind: str,
	key: str,
	state: str,
	opens: str | None,
	opens_on: date | None = None,
	due_days: int = DUE_DAYS,
	form: str | None = None,
	response: str | None = None,
	note: str | None = None,
	blocks_check_in: bool = False,
	is_confidential: bool = False,
	**values,
) -> dict:
	session = get_session(registration)
	is_waiting = bool(opens_on) and state != DONE
	return {
		# What a family does today for this season does not cover the later one.
		"key": f"{key} {opens_on}" if is_waiting else key,
		"kind": kind,
		"state": state,
		"opens": None if is_waiting else opens,
		"opens_on": opens_on if is_waiting else None,
		"form": form,
		"response": response,
		"registration": registration.name,
		"person": registration.attendee,
		"session": session.name,
		"session_title": session.title,
		"note": note,
		"due_on": getdate(add_days(session.start_date, -due_days)),
		"blocks_check_in": blocks_check_in,
		"is_confidential": is_confidential,
		**values,
	}


def get_rows(filters: dict) -> list[frappe._dict]:
	return frappe.get_all("Cmp Registration", filters=filters, fields=FIELDS, order_by="name")


def refresh_open() -> None:
	"""Every night, and after a change of a form or a camp week: every registration whose camp week is not over."""
	filters = {"end_date": (">=", nowdate())}
	for session in frappe.get_all("Cmp Session", filters=filters, pluck="name", order_by="start_date"):
		save_summaries({"event": session})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (a failure must not undo the camp weeks before it)


def refresh_subject(response: Document, method: str | None = None) -> None:
	# Nobody in a camp week is the subject of an inquiry.
	if response.subject:
		refresh_people(response.subject)


def refresh_person(doc: Document, method: str | None = None) -> None:
	"""After a change of a health form or a staff check, which can have had another person before."""
	refresh_people(doc.person, (doc.get_doc_before_save() or doc).person)


def refresh_people(*people: str) -> None:
	"""Bring the summary on the registrations of *people* up to date whose camp week is not over."""
	save_summaries({"attendee": ("in", people), "event.end_date": (">=", nowdate())})


def refresh_household(household: Document, method: str | None = None) -> None:
	"""After a change of the pickup list, or of who is a child there, which decides over forms and staff checks."""
	if household.has_value_changed("pickup_confirmed_on"):
		save_summaries({"household": household.name, "event.end_date": (">=", nowdate())})
	roles, before = (
		{(row.member, row.household_role) for row in home.members} if home else set()
		for home in (household, household.get_doc_before_save())
	)
	if changed := {person for person, _role in roles ^ before}:
		refresh_people(*changed)


def refresh_everyone() -> None:
	"""After a change of the adult age or of a season: who is a child, and then what each one needs."""
	derived.refresh_people()
	refresh_open()


def queue_refresh(doc: Document, method: str | None = None) -> None:
	"""After a change of a form, a camp week or a type of staff check that touches registrations: queue `refresh_open`,
	once for several.
	"""
	before = doc.get_doc_before_save()
	is_asking = True
	if doc.doctype == "Cmp Session":
		# Nobody is registered for a new one.
		is_asking = before
	elif doc.doctype == "Cmp Question Set":
		is_asking = any(form and form.is_active and form.needed_for != NOT_REQUIRED for form in (doc, before))
	if is_asking and any(doc.has_value_changed(field) for field in RULE_FIELDS[doc.doctype]):
		frappe.enqueue(
			refresh_open,
			queue="long",
			job_id="campit_refresh_open",
			deduplicate=True,
			enqueue_after_commit=True,
		)


def save_summaries(filters: dict) -> None:
	"""Store the summary on each registration that *filters* find where it changed, without a new change date."""
	rows = get_rows(filters)
	items = get_all_items(rows)
	for row in rows:
		summary = get_summary(row, items[row.name])
		if any((row[field] or None) != value for field, value in summary.items()):
			frappe.db.set_value("Cmp Registration", row.name, summary, update_modified=False)


def get_summary(
	registration: frappe._dict | Document, items: list[dict] | None = None
) -> dict[str, str | None]:
	"""`forms_status` and `missing_items` of *registration*, which has *items*."""
	if is_over(registration):
		return {field: registration.get(field) or None for field in ("forms_status", "missing_items")}
	if registration.status != CONFIRMED:
		return {"forms_status": None, "missing_items": None}
	if items is None:
		items = get_all_items([registration])[registration.name]
	missing = [item for item in items if is_to_fill_in(item)]
	names = dict.fromkeys(
		LABELS.get(item["kind"]) or item["label"]
		for item in missing
		if item["kind"] in LABELS or not item["is_confidential"]
	)
	return {"forms_status": MISSING if missing else COMPLETE, "missing_items": "\n".join(names) or None}


def get_missing_names(missing_items: str | None) -> list[str]:
	"""The lines of the field `missing_items`, in the language of the reader."""
	return [_(name) for name in (missing_items or "").splitlines()]
