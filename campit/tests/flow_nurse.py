# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The campers of flow_tests/test_nurse.py with their medicines, in the camp week of flow_staff_app.py, made with
bench execute. Their pass began ten minutes ago, so the clock of the site can say what it wants.
"""

from datetime import datetime, timedelta
from itertools import cycle

import frappe
from frappe.utils import now_datetime

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doses import get_last
from campit.tests import flow_staff_app
from campit.tests.flow_camp import delete_where, make_week
from campit.tests.flow_staff_app import WEEK
from campit.tests.people import make_household, make_person

FAMILY = "Flownurse"
NEXT_WEEK = "Flow Next Week"
ORDER = "Flow Ibuprofen"
CABINS = ("Flow Oak", "Flow Pine", "Flow Cedar")
NAMES = """Anna Ben Clara Daniel Esther Felix Grace Henry Isabel Jonas Karen Luke Miriam Noah Olivia Peter Ruth Simon
Tabitha Uriah Vera Walter Xenia Yannick Zoe Aaron Bella Caleb Dora Elias""".split()
# In the order of NAMES, and then again.
FORMS = (
	{
		"has_allergies": "Yes",
		"allergies": "Penicillin",
		"food_allergies": "Peanuts",
		"allergy_severity": "Severe",
		"needs_epinephrine": "Yes",
		"otc_permission": "Yes",
	},
	{"has_allergies": "No", "otc_permission": "Call Me First", "emergency_contact_name": "Lydia Flownurse"},
	{"has_allergies": "Yes", "food_allergies": "Milk", "allergy_severity": "Mild", "otc_permission": "No"},
	None,
)
MEDICINES = (
	{"medication_name": "Cetirizine", "dose": "1 tablet", "route": "By Mouth", "reason": "Hay fever"},
	{
		"medication_name": "Methylphenidate",
		"dose": "10 mg",
		"route": "By Mouth",
		"instructions": "With food.",
	},
	{"medication_name": "Fluticasone", "dose": "2 puffs", "route": "Inhaled", "reason": "Asthma"},
)

# Until which hour, and the name.
PASSES = ((10, "Breakfast"), (15, "Lunch"), (20, "Dinner"), (24, "Bedtime"))


def make(count: int = 3) -> dict[str, str]:
	"""*count* campers, each with one medicine at the pass of now. Returns when Clara's late dose was
	due, as a field for a time wants it.

	Anna's medicine is counted, the camp has none left of Ben's, and Clara also has one that is three hours late. Anna
	has one as needed, and the family of Ben has written down one more.
	"""
	remove_all()
	week = frappe.get_doc("Cmp Session", flow_staff_app.make()[WEEK])
	week.db_set("capacity", 60)
	now = now_datetime().replace(second=0, microsecond=0)
	field, _label = set_pass(now - timedelta(minutes=10))
	for name in CABINS:
		frappe.get_doc({"doctype": "Cmp Cabin", "room_name": name}).insert()

	places = {}
	for index, (name, form) in enumerate(zip(NAMES[:count], cycle(FORMS))):
		person = make_person(name, 8 + index % 5, last_name=FAMILY)
		parent = make_person("Lydia", 38, last_name=FAMILY, primary_phone=f"+1555010{index:04}")
		make_household(FAMILY, {parent.name: ADULT, person.name: CHILD})
		if form:
			phones = {"emergency_contact_phone": "+15550109999"} if "emergency_contact_name" in form else {}
			make_profile(person.name, confirmed_by_family_on=now.date(), **form, **phones)
		# The camp week began yesterday.
		registration = make_registration(week, person, override_reason="Came late")
		registration.db_set("cabin", CABINS[index % len(CABINS)])
		make_check_in(registration, arrived_on=now - timedelta(hours=20))
		places[name] = registration

		counts = {0: 10, 1: 0}.get(index)
		give(registration, now, counts, **MEDICINES[index % len(MEDICINES)], **{field: 1})

	late = now - timedelta(hours=3)
	times = {"other_time": late.strftime("%H:%M")}
	give(places["Clara"], now, None, medication_name="Amoxicillin", dose="5 ml", **times)
	inhaler = {
		"medication_name": "Salbutamol",
		"dose": "1 puff",
		"prn_instructions": "When breathing is hard.",
	}
	give(places["Anna"], now, None, **inhaler, is_prn=1)
	make_medication(
		places["Ben"].attendee, medication_name="Vitamin D", dose="1 drop", at_dinner=0, at_bedtime=1
	)
	frappe.get_doc(
		{
			"doctype": "Cmp Standing Order",
			"medication_name": ORDER,
			"dose": "200 mg",
			"reason": "Headache",
			"max_doses_per_day": 1,
		}
	).insert()
	return {"late_on": late.strftime("%Y-%m-%dT%H:%M")}


def come_late() -> dict[str, str]:
	"""The nurse expected Anna two days ago, and the gate wrote down only now that she is here. Returns when her dose was
	due, as a field for a time wants it."""
	now = now_datetime()
	anna = {"person.first_name": "Anna", "person.last_name": FAMILY}
	for name in frappe.get_all("Cmp Medication", {**anna, "first_dose_on": ("is", "set")}, pluck="name"):
		frappe.db.set_value("Cmp Medication", name, "first_dose_on", now - timedelta(days=2))
	for name in frappe.get_all("Cmp Check In", anna, pluck="name"):
		frappe.db.set_value("Cmp Check In", name, "arrived_on", now - timedelta(minutes=1))
	return {"due_on": (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")}


def set_pass(moment: datetime, label: str | None = None) -> tuple[str, str]:
	"""Let the pass *label*, or the one of this part of the day, begin at *moment*. Returns the field of a medicine for
	it, and its label.
	"""
	label = label or next(name for hour, name in PASSES if moment.hour < hour)
	frappe.db.set_single_value("Cmp Settings", f"{label.lower()}_time", moment.strftime("%H:%M:%S"))
	return f"at_{label.lower()}", label


def give(registration, now: datetime, count: int | None, **values) -> None:
	"""The nurse has accepted a medicine, with the first dose in the last four hours."""
	counts = {} if count is None else {"count_received": 10, "count_left": count, "count_per_dose": 1}
	times = [value for key, value in values.items() if key.startswith("at_") or key == "other_time"]
	first = {"first_dose_on": now - timedelta(hours=4)} if times else {}
	row = make_medication(registration.attendee, **{"at_dinner": 0, **values})
	copy = {"registration": registration.name, "event": registration.event, "status": "Accepted"}
	make_medication(
		registration.attendee,
		**{"at_dinner": 0, **values},
		**copy,
		**counts,
		**first,
		family_medication=row.name,
	)


def get_doses(name: str | None = None) -> dict[str, int]:
	"""{status: how many} of the doses that count, of everyone or of the camper *name*."""
	filters = {"person.last_name": FAMILY, **({"person.first_name": name} if name else {})}
	doses = get_last(filters)
	return {
		status: sum(dose.status == status for dose in doses) for status in {dose.status for dose in doses}
	}


def end_week() -> None:
	"""The camp week is over since yesterday, and everyone has left."""
	yesterday = now_datetime() - timedelta(days=1)
	filters = {"event.title": WEEK}
	for name in frappe.get_all("Cmp Check In", filters=filters, pluck="name"):
		frappe.db.set_value("Cmp Check In", name, {"status": "Released", "collected_at": yesterday})
	frappe.db.set_value(
		"Cmp Session",
		{"title": WEEK},
		{"start_date": yesterday.date() - timedelta(days=5), "end_date": yesterday.date()},
	)


def stay_on() -> None:
	"""Anna stays for the camp week that began two hours ago, and her medicines are still in the cabinet."""
	end_week()
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	week = make_week(NEXT_WEEK, 0)
	anna = frappe.get_doc("Cmp Person", {"first_name": "Anna", "last_name": FAMILY})
	registration = make_registration(week, anna, override_reason="Stays on")
	make_check_in(registration, arrived_on=now_datetime() - timedelta(hours=2))


def remove() -> None:
	remove_all()
	reset_passes()
	flow_staff_app.remove()


def reset_passes() -> None:
	settings = frappe.get_meta("Cmp Settings")
	for _hour, name in PASSES:
		field = f"{name.lower()}_time"
		frappe.db.set_single_value("Cmp Settings", field, settings.get_field(field).default)


def remove_all() -> None:
	people = frappe.get_all("Cmp Person", filters={"last_name": FAMILY}, pluck="name") or ["none"]
	for doctype in ("Cmp Medication Dose", "Cmp Health Visit", "Cmp Medication", "Cmp Health Profile"):
		delete_where(doctype, {"person": ("in", people)})
	delete_where("Cmp Check In", {"person": ("in", people)})
	delete_where("Cmp Standing Order", {"medication_name": ORDER})
	delete_where("Cmp Registration", {"event.title": NEXT_WEEK})
	delete_where("Cmp Session", {"title": NEXT_WEEK})
	flow_staff_app.remove_all()
	delete_where("Cmp Household", {"family_name": FAMILY})
	delete_where("Cmp Person", {"last_name": FAMILY})
	delete_where("Cmp Cabin", {"name": ("in", CABINS)})
