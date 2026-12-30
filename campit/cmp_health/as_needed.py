# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A medicine outside the Med Pass: one that a camper takes only when they need it, one that they carry themselves, and
one from the standing orders of the camp doctor.

Before each dose the nurse sees the allergies and every dose of the last 24 hours, whatever the medicine is called,
because the same thing has many names.
"""

from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import get_datetime, get_fullname, getdate, now_datetime

from campit.cmp_camp.derived import is_adult
from campit.cmp_camp.on_site import get_on_site
from campit.cmp_health.campers import check_camper, describe_people, get_phones, note_read
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import YES
from campit.cmp_health.doctype.cmp_medication.cmp_medication import ACCEPTED
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import GIVEN
from campit.cmp_health.doses import (
	ask,
	find_dose,
	get_given,
	get_given_on,
	get_last,
	insert_dose,
	take_from_count,
)
from campit.cmp_health.med_pass import SAVEPOINT, check_not_stopped, get_answer
from campit.cmp_health.medicines import check_reason, get_key, open_copy
from campit.cmp_staff.duty import NURSE, check_duty
from campit.orders import check_key, retry_when_busy
from campit.sealed import sealed_request

MEDICATION, STANDING_ORDER, VISIT = "Cmp Medication", "Cmp Standing Order", "Cmp Health Visit"
CALL_FIRST = "Call Me First"
WINDOW = timedelta(hours=24)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_as_needed() -> dict:
	"""Everyone who is at camp, to find whom the nurse has in front of her: {campers: [{person, name, cabin, medicines:
	[{medication_name, self_carry}]}]}. Those with a medicine of their own for this come first.
	"""
	weeks = check_duty(NURSE)
	note_read("campit.cmp_health.as_needed.get_as_needed", weeks)
	places = get_on_site([week.name for week in weeks])
	medicines = {}
	for row in get_medicines({"registration": ("in", [place.registration for place in places])}):
		medicines.setdefault(row.registration, []).append(
			{"medication_name": row.medication_name, "self_carry": row.self_carry}
		)
	names = frappe.get_all(
		"Cmp Person",
		filters={"name": ("in", [place.person for place in places])},
		fields=["name", "full_name"],
		as_list=True,
	)
	names = dict(names)
	campers = [
		{
			"person": place.person,
			"name": names[place.person],
			"cabin": place.cabin,
			"medicines": medicines.get(place.registration, []),
		}
		for place in places
	]
	return {"campers": sorted(campers, key=lambda camper: (not camper["medicines"], camper["name"]))}


def get_medicines(filters: dict) -> list[frappe._dict]:
	"""The medicines that belong to no pass alone: as needed, or carried by the camper."""
	return frappe.get_all(
		MEDICATION,
		filters={**filters, "status": ACCEPTED},
		or_filters={"is_prn": 1, "self_carry": 1},
		fields=[
			"name",
			"registration",
			"medication_name",
			"dose",
			"route",
			"reason",
			"instructions",
			"is_prn",
			"prn_instructions",
			"self_carry",
			"count_per_dose",
			"count_left",
		],
		order_by="medication_name, name",
	)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_camper(person: str) -> dict:
	"""What the nurse needs before she gives *person* something: describe_people, `medicines` of their own, `orders`
	of the camp doctor, `permission` for these, `phones` of the parents, and `given`, every dose of the last 24 hours,
	also one as needed that somebody corrected away, by its `status`, because that can be wrong too.

	`permission` is "Yes", "No", "Call Me First", "Adult" for somebody who answers for themselves, or None when nobody
	has answered.
	"""
	place = check_camper(person)
	note_read("campit.cmp_health.as_needed.get_camper", [frappe._dict(name=place.event)])
	medicines = get_medicines({"registration": place.registration})
	return {
		**describe_people([person])[person],
		"is_here": person in {row.person for row in get_on_site()},
		"permission": get_permission(person),
		"phones": get_phones(person),
		"medicines": [
			{
				**{
					key: row[key]
					for key in (
						"medication_name",
						"dose",
						"route",
						"reason",
						"instructions",
						"prn_instructions",
						"self_carry",
					)
				},
				"medication": row.name,
				"count_left": row.count_left if row.count_per_dose else None,
			}
			for row in medicines
		],
		"orders": frappe.get_all(
			STANDING_ORDER,
			filters={"is_active": 1},
			fields=[
				"name as standing_order",
				"medication_name",
				"dose",
				"route",
				"reason",
				"max_doses_per_day",
			],
			order_by="medication_name",
		),
		"given": [
			{
				"dose": row.name,
				"medication_name": row.medication_name,
				"amount": row.dose_given or row.dose,
				"status": row.status,
				"given_on": row.given_on,
				"recorded_on": get_datetime(row.creation),
				"by": get_fullname(row.owner if row.status != GIVEN else row.given_by),
				"why": row.reason if row.status == GIVEN else row.correction_reason,
			}
			for row in get_written(person, now_datetime() - WINDOW)
		],
	}


def get_written(person: str, since: datetime) -> list[frappe._dict]:
	filters = {"person": person, "pass_time": ("is", "not set"), "dose_date": (">=", getdate(since))}
	corrected_away = [row for row in get_last(filters) if row.status != GIVEN]
	return sorted(
		[*get_given([person], since), *corrected_away],
		key=lambda row: row.given_on or get_datetime(row.creation),
		reverse=True,
	)


def get_permission(person: str) -> str | None:
	if is_adult(*frappe.db.get_value("Cmp Person", person, ["life_stage", "birth_date"])):
		return "Adult"
	return frappe.db.get_value("Cmp Health Profile", {"person": person}, "otc_permission") or None


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def record_as_needed(
	person: str,
	reason: str,
	dose_key: str,
	medication: str | None = None,
	standing_order: str | None = None,
	given_on: str | None = None,
	parent_called: bool = False,
	notes: str | None = None,
	health_visit: str | None = None,
	dose_given: str | None = None,
	new_count: float | str | None = None,
	why_more: str | None = None,
) -> dict:
	"""Write down that *person* got their own *medication* or a *standing_order* because of *reason*. *dose_key* comes
	from the browser, and a second tap with it changes nothing. Returns {recorded, count_left}.

	With Call Me First, *parent_called* says that the nurse called and *notes* what the parent said. The refusal has
	`asks` "most" when it would be more than the camp doctor allows in 24 hours, which *why_more* answers, and "count" as
	in `record_dose`.
	"""
	# Two nurses who give one camper something go one after the other, or both would count the same doses.
	frappe.db.get_value("Cmp Person", person, "name", for_update=True)
	copy = open_copy(medication) if medication else None
	place = check_camper(person)
	check_key(dose_key)
	given = get_given([person], now_datetime() - 2 * WINDOW, for_update=True)
	if stored := next((row for row in given if row.dose_key == dose_key), None):
		return get_answer(copy, stored)
	reason = check_reason(reason)
	moment = get_given_on(given_on, now_datetime() - WINDOW)
	check_visit(health_visit, person)
	notes = (notes or "").strip()

	if copy:
		if (
			copy.registration != place.registration
			or copy.status != ACCEPTED
			or not (copy.is_prn or copy.self_carry)
		):
			frappe.throw(_("Choose a medicine of this camper."))
		check_not_stopped(copy, moment)
		order = None
	else:
		order = get_order(standing_order)
		check_permission(person, parent_called, notes)
		if more := check_most(order, [row for row in given if row.given_on > moment - WINDOW], why_more):
			notes = f"{notes}\n{more}" if notes else more

	medicine = copy or order
	used = copy.count_per_dose if copy else 0
	frappe.db.savepoint(SAVEPOINT)
	dose = insert_dose(
		person=person,
		medication=copy and copy.name,
		standing_order=order and order.name,
		medication_name=medicine.medication_name,
		dose=medicine.dose,
		dose_given=(dose_given or "").strip() or None,
		registration=copy.registration if copy else place.registration,
		event=copy.event if copy else place.event,
		status=GIVEN,
		dose_date=getdate(moment),
		given_on=moment,
		given_by=frappe.session.user,
		count_used=used,
		reason=reason,
		parent_called=parent_called,
		notes=notes or None,
		health_visit=health_visit,
		dose_key=dose_key,
	)
	if not dose:
		# It was given and corrected.
		return get_answer(copy, find_dose(dose_key=dose_key))
	try:
		if copy:
			take_from_count(copy, used, new_count)
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		raise
	return get_answer(copy, dose)


def check_visit(health_visit: str | None, person: str) -> None:
	if health_visit and frappe.db.get_value(VISIT, health_visit, "person") != person:
		frappe.throw(_("This visit belongs to somebody else. Open it again."))


def get_order(standing_order: str | None) -> frappe._dict:
	fields = ["name", "medication_name", "dose", "max_doses_per_day", "is_active"]
	order = standing_order and frappe.db.get_value(STANDING_ORDER, standing_order, fields, as_dict=True)
	if not order or not order.is_active:
		frappe.throw(_("Choose a medicine from the standing orders."))
	return order


def check_permission(person: str, parent_called: bool, notes: str) -> None:
	"""The answer of the parents to what the camp may give without a call. No answer is a No."""
	permission = get_permission(person)
	if permission in ("Adult", YES):
		return
	if permission != CALL_FIRST:
		frappe.throw(_("The parents have not allowed this. Call them, and do not give it."))
	if not parent_called or not notes:
		frappe.throw(_("Call a parent first, and write down what they said."))


def check_most(order: frappe._dict, given: list[frappe._dict], why_more: str | None) -> str | None:
	"""Ask when this dose is one more than the camp doctor allows after those *given* in 24 hours. Returns the line for
	the log.

	A medicine of the family with the same name counts too.
	"""
	if not order.max_doses_per_day:
		return None
	given = [
		row
		for row in given
		if row.standing_order == order.name or get_key(row.medication_name) == get_key(order.medication_name)
	]
	if len(given) < order.max_doses_per_day:
		return None
	why_more = (why_more or "").strip()
	if not why_more:
		ask(
			"most",
			_(
				"Doses of this medicine in the last 24 hours: {0}. The camp doctor allows {1}. Write down why you give one more."
			).format(len(given), order.max_doses_per_day),
		)
	return _("More than {0} doses in 24 hours: {1}").format(order.max_doses_per_day, why_more)
