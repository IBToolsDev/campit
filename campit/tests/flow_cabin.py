# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The cabin of flow_tests/test_cabin.py, made with bench execute: ten boys whose counselor is Micah, the flow user
Camp Counselor of flow_staff_app.py.
"""

from io import BytesIO

import frappe
from frappe.utils import add_days, add_years, now_datetime, nowdate
from PIL import Image

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.tests import flow_staff_app
from campit.tests.flow_camp import delete_where
from campit.tests.flow_staff_app import COUNSELOR, WEEK
from campit.tests.flow_users import delete, get_user, get_users
from campit.tests.people import make_person

CABIN = "Eagle Cabin"
REGISTRATION, INCIDENT, DECISION = "Cmp Registration", "Cmp Incident", "Cmp Decision"
# First name, last name, age, swim level and what the family wrote in the health form.
BOYS = (
	(
		"Ben",
		"Carter",
		9,
		"Swimmer",
		{"food_allergies": "Peanuts and tree nuts", "allergy_severity": "Severe"},
	),
	("Caleb", "Foster", 10, "Beginner", {}),
	("Daniel", "Hughes", 8, "", {}),
	("Eli", "Brooks", 9, "Swimmer", {"allergies": "Bee stings", "allergy_severity": "Mild"}),
	("Gideon", "Parker", 10, "Swimmer", {"diet": "No milk"}),
	("Isaac", "Morgan", 11, "Non-Swimmer", {}),
	("Jonah", "Reed", 9, "Beginner", {}),
	("Levi", "Sullivan", 10, "", {}),
	("Noah", "Bennett", 8, "Swimmer", {}),
	("Samuel", "Whitaker", 11, "Swimmer", {}),
)


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {first name: registration}. All of them are at camp."""
	remove_all()
	week = flow_staff_app.make()[WEEK]
	frappe.db.set_single_value("Cmp Settings", {"enable_decisions": 1, "phone": "+1 555 010 0100"})
	frappe.get_doc({"doctype": "Cmp Cabin", "room_name": CABIN}).insert()
	set_cabin(CABIN)

	session = frappe.get_doc("Cmp Session", week)
	boys = {}
	for number, (first_name, last_name, age, swim_level, health) in enumerate(BOYS):
		# Caleb has his birthday today, and nobody else in this camp week.
		since_birthday = 0 if first_name == "Caleb" else 100 + number
		birth_date = add_days(add_years(nowdate(), -age), -since_birthday)
		boy = make_person(first_name, last_name=last_name, birth_date=birth_date, photo_permission="Allowed")
		needs = {"needs_epinephrine": "Yes" if number == 0 else "No"}
		has_allergies = "Yes" if "allergy_severity" in health else "No"
		answers = {"has_allergies": has_allergies, **needs, **health}
		make_profile(boy.name, confirmed_by_family_on=nowdate(), **answers)
		registration = make_registration(session, boy, override_reason="He signed up late")
		registration.db_set({"cabin": CABIN, "swim_level": swim_level})
		if swim_level:
			registration.db_set("swim_tested_on", nowdate())
		make_check_in(registration, arrived_on=f"{add_days(nowdate(), -1)} 15:00")
		boys[first_name] = registration.name
	return boys


def send_two_away() -> None:
	"""Noah is with the nurse, and Samuel went to the dentist."""
	noah, samuel = (
		frappe.db.get_value(REGISTRATION, {"cabin": CABIN, "attendee.first_name": name}, ["name", "attendee"])
		for name in ("Noah", "Samuel")
	)
	week = frappe.db.get_value(REGISTRATION, noah[0], "event")
	visit = {"doctype": "Cmp Health Visit", "person": noah[1], "event": week, "registration": noah[0]}
	visit = frappe.get_doc({**visit, "visit_on": now_datetime(), "complaint": "Headache", "status": "Open"})
	visit.flags.ignore_validate = visit.flags.ignore_mandatory = True
	visit.insert()
	stay = frappe.get_doc(CHECK_IN, {"registration": samuel[0]})
	stay.status, stay.collected_at = RELEASED, now_datetime()
	stay.save_by_code()


def give_photo(registration: str) -> None:
	"""A photo of one color for a camper."""
	person = frappe.get_doc("Cmp Person", frappe.db.get_value(REGISTRATION, registration, "attendee"))
	picture = BytesIO()
	Image.new("RGB", (400, 400), "seagreen").save(picture, "JPEG")
	photo = {"doctype": "File", "file_name": "flow.jpg", "is_private": 1, "content": picture.getvalue()}
	photo |= {"attached_to_doctype": person.doctype, "attached_to_name": person.name}
	person.db_set("photo", frappe.get_doc({**photo, "attached_to_field": "photo"}).insert().file_url)


def set_cabin(cabin: str | None) -> None:
	"""Give Micah a cabin. Without one he sees what the lifeguard sees."""
	place = {"event.title": WEEK, "attendee.user": get_user(COUNSELOR).name}
	frappe.db.set_value(REGISTRATION, frappe.db.get_value(REGISTRATION, place), "cabin", cabin)


def forbid_decisions() -> None:
	frappe.db.set_single_value("Cmp Settings", "enable_decisions", 0)


def get_incident() -> dict:
	"""The one incident that a flow user reported, with the names of its people."""
	[name] = frappe.get_all(INCIDENT, filters={"reported_by": ("in", get_users())}, pluck="name")
	incident = frappe.get_doc(INCIDENT, name)
	fields = ("incident_type", "severity", "narrative", "action_taken", "area", "is_confidential")
	names = [
		frappe.db.get_value("Cmp Person", row.person, "first_name") or row.person_name
		for row in incident.persons
	]
	return {**{field: incident.get(field) for field in fields}, "people": names}


def get_swim_level(registration: str) -> dict:
	return {"swim_level": frappe.db.get_value(REGISTRATION, registration, "swim_level")}


def remove() -> None:
	remove_all()
	frappe.db.set_single_value("Cmp Settings", {"enable_decisions": 1, "phone": None})
	flow_staff_app.remove()


def remove_all() -> None:
	"""Remove the boys with all that was written down about them, before the camp week goes."""
	in_week = {"event.title": WEEK}
	delete_where(INCIDENT, {"reported_by": ("in", get_users())})
	for doctype in (DECISION, "Cmp Health Visit", CHECK_IN):
		delete_where(doctype, in_week)
	registrations = frappe.get_all(REGISTRATION, filters=in_week, fields=["name", "attendee", "is_staff"])
	for registration in registrations:
		if not registration.is_staff:
			delete(REGISTRATION, registration.name)
			delete_where("Cmp Health Profile", {"person": registration.attendee})
			delete("Cmp Person", registration.attendee)
	delete_where("Cmp Cabin", {"room_name": CABIN})
