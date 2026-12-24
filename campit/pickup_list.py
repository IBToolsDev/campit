# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pickup list on the Family screen: who from outside the household may collect its children.

Only a guardian of the household sees and changes it, and not one whom a restriction keeps from a child there. The
list ends with "These adults may collect my child.", which counts for one season. Whether the camp hands a child
over is another question: campit/cmp_camp/pickup.py leaves out who must not collect them, and says nothing here.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from campit.accounts import get_tidy_name
from campit.cmp_camp.derived import ADULT, CHILD, get_renewal_day
from campit.cmp_camp.household import (
	can_change_household,
	get_household_to_change,
	get_own_person,
	refuse_household_change,
)
from campit.cmp_camp.pickup import PICKUP, is_confirmed
from campit.cmp_camp.seats import CONFIRMED
from campit.orders import retry_when_busy
from campit.photos import get_address, replace_photo, send_photo, take_photo

FIELDS = ("name", "person_name", "relationship", "phone", "camper", "valid_until", "photo")


def get_pickup_list(household: Document) -> dict:
	"""The pickup list of *household* for the Family screen. The caller checks that the user may change it.

	`always` names the adults who need no entry. `is_confirmed` is about the last camp week that the household has
	registered a child for, so that a list which the camp asks for has its button.
	"""
	children = [row.member for row in household.members if row.household_role == CHILD]
	filters = {
		"attendee": ("in", children),
		"household": household.name,
		# Nobody collects a junior counselor.
		"is_staff": 0,
		"status": CONFIRMED,
		"event.end_date": (">=", nowdate()),
	}
	starts = frappe.get_all("Cmp Registration", filters=filters, pluck="event.start_date")
	# For a camp week of a later season nobody can confirm it yet.
	starts = [start for start in starts if get_renewal_day(start) <= getdate()]
	names = dict(
		frappe.get_all(
			"Cmp Person",
			filters={"name": ("in", [row.member for row in household.members])},
			fields=["name", "full_name"],
			as_list=True,
		)
	)
	return {
		"people": get_entries({"family": household.name, "camper": ("in", ("", None, *children))}),
		"always": [names[row.member] for row in household.members if row.household_role == ADULT],
		"relationships": frappe.get_all("Cmp Relation Type", pluck="name", order_by="name"),
		"confirmed_on": household.pickup_confirmed_on,
		"is_confirmed": is_confirmed(household.name, max(starts, default=getdate())),
	}


def get_entries(filters: dict) -> list[frappe._dict]:
	rows = frappe.get_all(PICKUP, filters=filters, fields=list(FIELDS), order_by="person_name, name")
	for row in rows:
		row.photo = get_address("campit.pickup_list.get_pickup_photo", row.photo, pickup=row.name)
	return rows


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def add_pickup(
	person_name: str,
	relationship: str | None = None,
	phone: str | None = None,
	camper: str | None = None,
	valid_until: str | None = None,
) -> dict:
	"""Put someone on the pickup list of the signed-in guardian, for all children or for *camper* alone, and return
	the entry. A second tap returns the same one.
	"""
	household = get_household_to_change()
	if not household:
		refuse_household_change()
	values = get_values(
		person_name=person_name,
		relationship=relationship,
		phone=phone,
		camper=camper,
		valid_until=valid_until,
	)
	same = {"family": household.name, "person_name": values["person_name"], "camper": values["camper"]}
	same = {field: value or ("is", "not set") for field, value in same.items()}
	if found := frappe.db.get_value(PICKUP, same, ["name", *values], as_dict=True):
		if any((found[field] or None) != value for field, value in values.items()):
			frappe.throw(_("{0} is on your list already.").format(values["person_name"]))
		return get_entries({"name": found.name})[0]

	pickup = frappe.get_doc({"doctype": PICKUP, "family": household.name, **values})
	pickup.insert(ignore_permissions=True)
	return get_entries({"name": pickup.name})[0]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_pickup(
	pickup: str,
	person_name: str | None = None,
	relationship: str | None = None,
	phone: str | None = None,
	camper: str | None = None,
	valid_until: str | None = None,
) -> dict:
	"""Change the details of an entry that are given. An empty text clears one."""
	doc = get_own_pickup(pickup)
	given = {
		"person_name": person_name,
		"relationship": relationship,
		"phone": phone,
		"camper": camper,
		"valid_until": valid_until,
	}
	doc.update(get_values(**{field: value for field, value in given.items() if value is not None}))
	if doc.has_value_changed("person_name"):
		# Somebody else than whom the office chose.
		doc.person = None
	doc.save(ignore_permissions=True)
	return get_entries({"name": pickup})[0]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def remove_pickup(pickup: str) -> None:
	"""Take someone off the list. A second tap changes nothing."""
	if frappe.db.exists(PICKUP, pickup):
		doc = get_own_pickup(pickup)
		frappe.delete_doc(PICKUP, doc.name, ignore_permissions=True, delete_permanently=True)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def confirm_pickup_list(people: list[str]) -> str:
	"""Keep that the signed-in guardian said today: "These adults may collect my child."

	*people* are the entries that they saw, because another guardian can have changed the list. Returns the day.
	"""
	household = get_household_to_change()
	if not household:
		refuse_household_change()
	if {row["name"] for row in get_pickup_list(household)["people"]} != set(people):
		frappe.throw(_("Someone changed this list in the meantime. Please look at it again."))
	household.pickup_confirmed_on = nowdate()
	household.save(ignore_permissions=True)
	return household.pickup_confirmed_on


@frappe.whitelist(methods=["GET"])
def get_pickup_photo(pickup: str) -> None:
	"""The photo of someone on the pickup list of the signed-in guardian."""
	own = get_own_person()
	family = frappe.db.get_value("Cmp Person", own, "family")
	photo = frappe.db.get_value(PICKUP, {"name": pickup, "family": family or ""}, "photo")
	send_photo(photo if photo and can_change_household(own, family) else None)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_pickup_photo(pickup: str) -> None:
	"""Take the uploaded file as the photo of someone on the list, instead of the one before."""
	take_photo(get_own_pickup(pickup))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def remove_pickup_photo(pickup: str) -> None:
	replace_photo(get_own_pickup(pickup), None)


def get_own_pickup(name: str) -> Document:
	"""An entry on the list of the signed-in guardian, or a refusal for another one and one that does not exist."""
	household = get_household_to_change()
	if not household or not frappe.db.exists(PICKUP, {"name": name, "family": household.name}):
		frappe.throw(_("This person is not on your pickup list."), frappe.PermissionError)
	return frappe.get_doc(PICKUP, name)


def get_values(**given: str | None) -> dict:
	"""The details in *given* as Campit keeps them, with None for an empty one."""
	values = {field: (value or "").strip() or None for field, value in given.items()}
	if "person_name" in values:
		if not values["person_name"]:
			frappe.throw(_("Enter the name."))
		values["person_name"] = get_tidy_name(values["person_name"])
	if values.get("valid_until"):
		values["valid_until"] = getdate(values["valid_until"])
		if values["valid_until"] < getdate():
			frappe.throw(_("The last day is over already."))
	return values
