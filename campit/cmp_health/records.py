# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Joining the two health forms of one person, and deleting what Campit knows about someone's health.

No role may delete these records. The nurse does it here: nothing stays in Deleted Document, and Frappe's Access
Log says who did it. A family that asks for its data, or asks the camp to forget it, gets it from Camp Health
too, and never from the data request of the site.
"""

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.utils import escape_html, nowdate

from campit.cmp_camp.on_site import get_on_site
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import (
	DOCUMENTS,
	FAMILY_FIELDS,
	YES,
)
from campit.cmp_health.doctype.cmp_medication.cmp_medication import ACCEPTED, get_medications
from campit.orders import retry_when_busy
from campit.sealed import sealed_request

PROFILE, MEDICATION = "Cmp Health Profile", "Cmp Medication"
DOSE, VISIT = "Cmp Medication Dose", "Cmp Health Visit"


@frappe.whitelist(methods=["GET"])
@sealed_request
def compare_profiles(profile: str, other: str) -> dict:
	"""{version of *other*, rows of {label, values of both}} for two people who are the same."""
	docs = [frappe.get_doc(PROFILE, name) for name in (profile, other)]
	for doc in docs:
		doc.check_permission("read")
	make_access_log(doctype=PROFILE, document=other, method="Compare Health Forms")
	rows = []
	for field in (
		*FAMILY_FIELDS,
		*DOCUMENTS,
		"confirmed_by_family_on",
		"staff_note",
		"staff_activity_limits",
	):
		values = [doc.get_formatted(field) if doc.get(field) else None for doc in docs]
		if any(values):
			rows.append({"label": docs[0].meta.get_translated_label(field), "values": values})
	return {"version": docs[1].version, "rows": rows}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def join_profiles(keep: str, remove: str, modified: str) -> None:
	"""Give the medicines, the doses and the visits of the health form *remove* to the person of *keep*, and delete
	*remove*, which the nurse read as of *modified*. The nurse has typed into *keep* what only *remove* said.

	The person of *remove* loses the medicines and the allergies, so it is refused while that is the one who is at camp or
	registered for it.
	"""
	if keep == remove:
		frappe.throw(_("Choose two health forms."))
	# Always in one order, so that two requests don't wait for each other.
	docs = {name: frappe.get_doc(PROFILE, name, for_update=True) for name in sorted((keep, remove))}
	for doc in docs.values():
		doc.check_permission("write")
	kept, removed = docs[keep], docs[remove]
	removed.check_is_seen(modified, is_stored=False)
	if is_at_camp(removed.person) or has_running_medicine(removed.person):
		frappe.throw(_("This camper is at camp. Open their health form and join the other one into it."))
	if is_registered(removed.person) and not is_registered(kept.person):
		frappe.throw(
			_(
				"This camper is registered for a camp week. Open their health form and join the other one into it."
			)
		)

	move_records(removed.person, kept.person)
	delete(PROFILE, remove)
	if get_medications(kept.person):
		kept.takes_medications = YES
	# A new `modified`, for a family that has the form open without these medicines.
	kept.save()
	make_access_log(doctype=PROFILE, document=keep, method="Join Health Forms", filters={"deleted": remove})


def move_records(old: str, new: str) -> None:
	"""Nothing else about these records changes, and most of them stay as they are for ever. So this passes their
	controllers, and the 24 hours before a dose are whole at once.
	"""
	name = frappe.db.get_value("Cmp Person", new, "full_name")
	for doctype in (MEDICATION, DOSE, VISIT):
		values = {"person": new, "person_name": name} if doctype == MEDICATION else {"person": new}
		frappe.db.set_value(doctype, {"person": old}, values)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def delete_health_records(person: str) -> None:
	"""Delete the health form of *person* with its documents, and their medicines, doses and visits, for good.

	Not while they are at camp, because their medicines would vanish from the Med Pass.
	"""
	frappe.only_for("Camp Health")
	if is_at_camp(person):
		frappe.throw(_("This camper is at camp."))
	found = [
		(doctype, name)
		for doctype in (DOSE, VISIT, MEDICATION, PROFILE)
		for name in frappe.get_all(doctype, filters={"person": person}, pluck="name")
	]
	for doctype, name in found:
		delete(doctype, name)
	if found:
		make_access_log(doctype=PROFILE, method="Delete Health Records", filters={"person": person})


def is_at_camp(person: str) -> bool:
	return any(row.person == person for row in get_on_site())


def is_registered(person: str) -> bool:
	"""Whether *person* has a confirmed place in a camp week that is not over."""
	place = {"attendee": person, "status": CONFIRMED, "event.end_date": (">=", nowdate())}
	return bool(frappe.get_all("Cmp Registration", filters=place, limit=1))


def has_running_medicine(person: str) -> bool:
	"""Whether the nurse has accepted a medicine of *person* for a camp week that is not over."""
	filters = {"person": person, "status": ACCEPTED, "registration": ("is", "set")}
	registrations = frappe.get_all(MEDICATION, filters=filters, pluck="registration")
	running = {"name": ("in", registrations), "event.end_date": (">=", nowdate())}
	return bool(registrations and frappe.get_all("Cmp Registration", filters=running, limit=1))


def delete(doctype: str, name: str) -> None:
	"""Delete without the copy that Frappe would keep. The caller checks the right."""
	frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)


def refuse_two_profiles(old: str, new: str) -> None:
	"""Stop the office when it makes one out of two people who both have a health form."""
	if frappe.db.count(PROFILE, {"person": ("in", (old, new))}) < 2:
		return
	names = [frappe.db.get_value("Cmp Person", person, "full_name") for person in (old, new)]
	frappe.throw(
		_(
			"{0} and {1} both have a health form, and one person can only keep one. Ask the nurse to join the two health forms first. Then merge again."
		).format(*(frappe.bold(escape_html(name)) for name in names))
	)


def refresh_names(person: str) -> None:
	"""After a new name of *person*. Their family may have the health form open, so `modified` stays."""
	name = frappe.db.get_value("Cmp Person", person, "full_name")
	for doctype in (PROFILE, MEDICATION):
		frappe.db.set_value(doctype, {"person": person}, "person_name", name, update_modified=False)
