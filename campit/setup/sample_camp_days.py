# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp weeks of the sample camp that run while somebody looks at it: one with nights, in its middle, and a day
camp.

Each moment is counted from the one in which the sample camp is made, and none lies in the future. So the camp app
shows a camp at work whatever the clock says, also a few minutes after midnight, when a demo site makes its camp anew.
"""

from datetime import date, datetime, time, timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, get_datetime, getdate, now_datetime

from campit.cmp_camp.day_codes import get_day_code, is_on
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import CLOSED
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import CAMP_APP, DESK
from campit.cmp_camp.eligibility import get_fitting_selections
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.readiness import save_summaries
from campit.cmp_health.doctype.cmp_medication.cmp_medication import ACCEPTED
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import GIVEN, MISSED
from campit.cmp_health.doses import insert_dose
from campit.cmp_health.med_pass import MISSED_AFTER
from campit.cmp_health.medicines import get_counts, make_copy
from campit.cmp_health.passes import MARGIN, get_days, get_due, get_slots, get_weeks
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import CLEARED
from campit.setup.sample_data import HEALTH_FORMS as FIRST_HEALTH_FORMS
from campit.setup.sample_data import (
	SAMPLE_DOMAIN,
	add_health_forms,
	add_households,
	add_person,
	add_registration,
	add_staff_checks,
	get_login_users,
	get_newest,
	get_samples,
	sign_form,
)
from campit.setup.starter_forms import MEDICAL_CONSENT, RELEASE_WAIVER

NIGHTS, DAYS = "Adventure Week", "Explorer Day Camp"
# Title, type, days from today, nights, the first and the last grade, places. They cost nothing.
WEEKS = (
	(NIGHTS, "Resident Week", -3, 5, "Grade 3", "Grade 12", 40),
	(DAYS, "Day Camp Week", -1, 4, "Kindergarten", "Grade 5", 24),
)
ARRIVAL, DEPARTURE = time(15), time(10)
# Nobody registers for a camp week that runs. So they are made this many days later, and begin when everyone is in them.
DAYS_LATER = 10

# The staff beside the logins, and the checks of everyone who is on duty: all of them current.
STAFF = (("Esther", "Persia", "Female", 22), ("Barnabas", "Cyprus", "Male", 25))
CHECKED = (
	("Esther", "Persia"),
	("Barnabas", "Cyprus"),
	("Nehemiah", "Susa"),
	("Luke", "Antioch"),
	("Deborah", "Ephraim"),
)

# As in sample_data.HOUSEHOLDS.
HOUSEHOLDS = (
	(
		"Israel",
		"62 Hickory Street",
		("Jacob", "Israel", "Male", ADULT, None, 43),
		("Leah", "Israel", "Female", ADULT, "Wife", 41),
		# All twelve sons. Joseph, Benjamin and their sister have places in these camp weeks.
		("Reuben", "Israel", "Male", CHILD, "Son", 12),
		("Simeon", "Israel", "Male", CHILD, "Son", 11),
		("Levi", "Israel", "Male", CHILD, "Son", 10),
		("Judah", "Israel", "Male", CHILD, "Son", 10),
		("Dan", "Israel", "Male", CHILD, "Son", 9),
		("Naphtali", "Israel", "Male", CHILD, "Son", 9),
		("Gad", "Israel", "Male", CHILD, "Son", 8),
		("Asher", "Israel", "Male", CHILD, "Son", 8),
		("Issachar", "Israel", "Male", CHILD, "Son", 7),
		("Zebulun", "Israel", "Male", CHILD, "Son", 7),
		("Dinah", "Israel", "Female", CHILD, "Daughter", 7),
		("Joseph", "Israel", "Male", CHILD, "Son", 6),
		("Benjamin", "Israel", "Male", CHILD, "Son", 1),
	),
	(
		"Gibeah",
		"27 Spring Road",
		("Ahinoam", "Gibeah", "Female", ADULT, None, 40),
		("Merab", "Gibeah", "Female", CHILD, "Daughter", 7),
		("Jonathan", "Gibeah", "Male", CHILD, "Son", 5),
		("Michal", "Gibeah", "Female", CHILD, "Daughter", 3),
	),
	(
		"Capernaum",
		"90 Mill Lane",
		("Alphaeus", "Capernaum", "Male", ADULT, None, 46),
		("Joanna", "Capernaum", "Female", ADULT, "Wife", 44),
		("Matthew", "Capernaum", "Male", CHILD, "Son", 8),
		("Talitha", "Capernaum", "Female", CHILD, "Daughter", 5),
	),
	(
		"Philippi",
		"11 Harvest Way",
		("Lydia", "Philippi", "Female", ADULT, None, 39),
		("Clement", "Philippi", "Male", CHILD, "Son", 7),
		("Euodia", "Philippi", "Female", CHILD, "Daughter", 4),
	),
	(
		"Cyrene",
		"73 Garden Street",
		("Simon", "Cyrene", "Male", ADULT, None, 45),
		("Persis", "Cyrene", "Female", ADULT, "Wife", 42),
		("Candace", "Cyrene", "Female", CHILD, "Daughter", 9),
		("Rufus", "Cyrene", "Male", CHILD, "Son", 7),
	),
	(
		"Rome",
		"8 Station Road",
		("Claudia", "Rome", "Female", ADULT, None, 37),
		("Julia", "Rome", "Female", CHILD, "Daughter", 6),
		("Linus", "Rome", "Male", CHILD, "Son", 4),
	),
	(
		"Galilee",
		"150 Ridge Road",
		("Zebedee", "Galilee", "Male", ADULT, None, 41),
		("James", "Galilee", "Male", CHILD, "Son", 8),
		("John", "Galilee", "Male", CHILD, "Son", 5),
	),
	(
		"Bethsaida",
		"35 Church Street",
		("Chloe", "Bethsaida", "Female", ADULT, None, 38),
		("Philip", "Bethsaida", "Male", CHILD, "Son", 7),
		("Rhoda", "Bethsaida", "Female", CHILD, "Daughter", 6),
	),
)

# Name, type, area, gender, beds, and whether only staff sleep there.
CABINS = (
	("Eagle", "Cabin", "North Hill", "Male", 12, 0),
	("Robin", "Cabin", "North Hill", "Female", 12, 0),
	("Cedar Lodge", "Room", "Lakeside", "Mixed", 6, 1),
	("Pathfinders", "Group", None, "Mixed", 12, 0),
)
# Who serves in which camp week, as what, and in which cabin. Dorcas Joppa has not come, because one of her checks ended.
SERVING = (
	(("Timothy", "Lystra"), NIGHTS, "Counselor", "Eagle"),
	(("Esther", "Persia"), NIGHTS, "Counselor", "Robin"),
	(("Dorcas", "Joppa"), NIGHTS, "Volunteer", "Cedar Lodge"),
	(("Barnabas", "Cyprus"), DAYS, "Counselor", "Pathfinders"),
)
NOT_ON_DUTY = ("Dorcas", "Joppa")

# The church that came on one bus, its leader, and who came with it.
GROUP = ("Hope Fellowship", ("Zebedee", "Galilee"))
BY_BUS = (("James", "Galilee"), ("John", "Galilee"), ("Philip", "Bethsaida"), ("Rhoda", "Bethsaida"))
# The camp week with nights: the camper, the cabin, and what they showed in the water.
CAMPERS = (
	(("Joseph", "Israel"), "Eagle", "Swimmer"),
	(("Jonathan", "Gibeah"), "Eagle", "Beginner"),
	(("Matthew", "Capernaum"), "Eagle", "Swimmer"),
	(("Clement", "Philippi"), "Eagle", "Swimmer"),
	(("Rufus", "Cyrene"), "Eagle", "Beginner"),
	(("Linus", "Rome"), "Eagle", "Non-Swimmer"),
	(("James", "Galilee"), "Eagle", "Swimmer"),
	(("John", "Galilee"), "Eagle", None),
	(("Philip", "Bethsaida"), "Eagle", "Swimmer"),
	(("Mark", "Jerusalem"), "Eagle", None),
	(("Othniel", "Kadesh"), "Eagle", "Beginner"),
	(("Dinah", "Israel"), "Robin", "Swimmer"),
	(("Merab", "Gibeah"), "Robin", "Swimmer"),
	(("Talitha", "Capernaum"), "Robin", "Beginner"),
	(("Euodia", "Philippi"), "Robin", "Non-Swimmer"),
	(("Candace", "Cyrene"), "Robin", "Swimmer"),
	(("Julia", "Rome"), "Robin", None),
	(("Rhoda", "Bethsaida"), "Robin", "Beginner"),
	(("Achsah", "Kadesh"), "Robin", "Swimmer"),
	# This family is late, and has no cabin yet.
	(("Samuel", "Ramah"), None, None),
	(("Jemimah", "Ramah"), None, None),
	(("Joel", "Ramah"), None, None),
)
AT_THE_DENTIST = ("Rufus", "Cyrene")
HAS_BIRTHDAY = ("Jonathan", "Gibeah")
# She brings a medicine. Nothing but this consent was missing for the gate to let her in.
CONSENTED = ("Jemimah", "Ramah")
# The day camp: the camper, and whether they came yesterday and today.
DAY_CAMPERS = (
	(("Aaron", "Goshen"), True, True),
	(("Benjamin", "Israel"), True, True),
	(("Isaac", "Hebron"), False, True),
	(("Mary", "Bethany"), True, False),
	(("Michal", "Gibeah"), True, False),
	(("John", "Judea"), True, False),
)
# He came yesterday, and nobody wrote down who took him home.
NOT_RELEASED = ("John", "Judea")
# Children of sample_data.HOUSEHOLDS who come to another camp week too, and signed the waivers for that one.
SIGNED_BEFORE = (
	("Mark", "Jerusalem"),
	("Othniel", "Kadesh"),
	("Achsah", "Kadesh"),
	("Mary", "Bethany"),
	("Samuel", "Ramah"),
	("Jemimah", "Ramah"),
	("Joel", "Ramah"),
)

# These two have no health form, and the forms of the other families that are not here say nothing.
NO_HEALTH_FORM = (("Samuel", "Ramah"), ("Isaac", "Hebron"))
NOTHING = ({}, {"staff_note": None})
# As in sample_data.HEALTH_FORMS: what the family typed, and what the nurse wrote for staff.
HEALTH_FORMS = {
	("Dinah", "Israel"): ({"otc_permission": "Call Me First"}, {"staff_note": None}),
	("Matthew", "Capernaum"): (
		{"food_allergies": "Shellfish", "allergy_severity": "Moderate", "needs_epinephrine": "No"},
		{"staff_note": "No shrimp or crab. The kitchen knows."},
	),
	("Candace", "Cyrene"): (
		{"allergies": "Penicillin", "allergy_severity": "Severe", "needs_epinephrine": "No"},
		{"staff_note": None},
	),
	("Euodia", "Philippi"): ({"diet": "No milk"}, {"staff_note": "Soy milk is in the kitchen."}),
	("James", "Galilee"): (
		{"conditions": "Broke his left arm in spring", "activity_limits": "No climbing wall"},
		{"staff_note": None, "staff_activity_limits": "No climbing wall"},
	),
}
# The medicines at camp: the camper, the medicine in the words of the family, and how many the camp got. The first one
# has a time of its own, two hours ago, and nobody has given it yet. The last dose of the second one was missed.
MEDICINES = (
	(
		("Joseph", "Israel"),
		{"medication_name": "Amoxicillin", "dose": "1 capsule, 250 mg", "reason": "Ear infection"},
		12,
	),
	(
		("Clement", "Philippi"),
		{
			"medication_name": "Saline Nose Spray",
			"dose": "1 spray on each side",
			"route": "Nose Spray",
			"reason": "Dry nose",
			"at_breakfast": 1,
			"at_dinner": 1,
		},
		None,
	),
	(
		("Julia", "Rome"),
		{
			"medication_name": "Methylphenidate",
			"dose": "1 tablet, 10 mg",
			"reason": "Attention",
			"at_breakfast": 1,
			"at_lunch": 1,
		},
		14,
	),
	(
		("Talitha", "Capernaum"),
		{"medication_name": "Melatonin", "dose": "1 tablet, 1 mg", "reason": "Sleep", "at_bedtime": 1},
		8,
	),
)
LATE, MISSED_ONE = ("Joseph", "Israel"), ("Clement", "Philippi")
LATE_SINCE = timedelta(hours=2)
# What the camp doctor allows: the medicine, the dose, how, for what, and how often in 24 hours.
STANDING_ORDERS = (
	("Acetaminophen", "1 tablet, 325 mg", "By Mouth", "Headache or fever", 3),
	("Antacid", "2 chewable tablets", "By Mouth", "Upset stomach", 2),
	("Hydrocortisone Cream", "A thin layer", "On the Skin", "Itching from an insect bite", 3),
)
IN_THE_HEALTH_CENTER = ("Merab", "Gibeah")
HURT, DECIDED = ("Jonathan", "Gibeah"), ("Matthew", "Capernaum")

# A day of the camp week with nights: start, end, what, for whom, where, and a note for the staff.
DAY = (
	("08:00", "08:45", "Breakfast", "Everyone", "Dining Hall", None),
	("09:00", "09:45", "Bible Lesson", "Everyone", "Chapel", "John 15. Bring a Bible and a pencil."),
	("12:00", "12:45", "Lunch", "Everyone", "Dining Hall", None),
	("12:45", "13:15", "Staff Meeting", "Staff", "Office Porch", None),
	("16:00", "17:00", "Swimming", "Boys", "Lake", "Look at the swim levels first."),
	("16:00", "17:00", "Field Games", "Girls", "Field", None),
	("18:00", "18:45", "Supper", "Everyone", "Dining Hall", None),
	("20:00", "21:00", "Campfire", "Everyone", "Fire Ring", None),
	("21:30", None, "Lights Out", "Everyone", "Cabins", None),
)
# What the cabins take turns at.
BLOCKS, ACTIVITIES = (("10:00", "11:00"), ("14:00", "15:00")), ("Archery", "Canoeing", "Crafts")
DAY_CAMP_DAY = (
	("09:00", "09:30", "Songs and Bible Story", "Everyone", "Chapel", None),
	("10:00", "11:30", "Nature Walk", "Everyone", "Lake Trail", "Take the first aid bag."),
	("12:00", "12:45", "Lunch", "Everyone", "Dining Hall", None),
	("14:00", "15:00", "Water Games", "Everyone", "Field", None),
)


def add_camp_days() -> None:
	"""Make the two running camp weeks with their people, and all that has happened there since they began."""
	for first_name, last_name, gender, age in STAFF:
		add_person(first_name, last_name, gender, age=age)
	add_households(HOUSEHOLDS)
	give_birthday(HAS_BIRTHDAY)
	add_staff_checks(
		(person, check_type, CLEARED, 45)
		for person in CHECKED
		for check_type in ("Background Check", "Child Protection Training")
	)
	cabins = {name: add_cabin(name, *values) for name, *values in CABINS}
	weeks = {values[0]: add_week(*values) for values in WEEKS}
	places = add_places(weeks, cabins)
	let_begin(weeks)
	add_schedules(weeks, cabins)
	add_forms(places)
	save_summaries({"event": ("in", [week.name for week in weeks.values()])})

	add_stays(weeks, places)
	add_medicines(places)
	add_visit(places[IN_THE_HEALTH_CENTER], add_standing_orders())
	add_incident(places[HURT])
	add_decision(places[DECIDED])


def find_person(person: tuple[str, str]) -> str:
	first_name, last_name = person
	return get_newest("Cmp Person", first_name=first_name, last_name=last_name)


def give_birthday(person: tuple[str, str]) -> None:
	"""Let *person* have a birthday today, at the age that they have."""
	child = frappe.get_doc("Cmp Person", find_person(person))
	child.birth_date = add_years(getdate(), -child.age)
	child.save(ignore_permissions=True)


def add_cabin(name: str, cabin_type: str, area: str | None, gender: str, capacity: int, is_staff: int) -> str:
	if frappe.db.exists("Cmp Cabin", name):
		# The camp has its own with this name.
		name = f"{name} 2"
	cabin = {
		"doctype": "Cmp Cabin",
		"room_name": name,
		"cabin_type": cabin_type,
		"area": area,
		"gender": gender,
		"capacity": capacity,
		"is_staff_housing": is_staff,
	}
	return frappe.get_doc(cabin).insert(ignore_permissions=True).name


def add_week(
	title: str, session_type: str, in_days: int, nights: int, min_grade: str, max_grade: str, capacity: int
) -> Document:
	start = add_days(getdate(), in_days + DAYS_LATER)
	week = {
		"doctype": "Cmp Session",
		"title": title,
		"description": _("A made-up camp week to try Campit with. It runs now."),
		"session_type": session_type,
		"start_date": start,
		"end_date": add_days(start, nights),
		"min_grade": min_grade,
		"max_grade": max_grade,
		"capacity": capacity,
		"health_form_needed": "Children Only",
		"publish": 1,
		# The day camp has no hours, or everyone would be late home on an evening.
		**({"start_time": ARRIVAL, "end_time": DEPARTURE} if title == NIGHTS else {}),
	}
	week = frappe.get_doc(week)
	week.add_preset_rows()
	return week.insert(ignore_permissions=True)


def add_places(weeks: dict[str, Document], cabins: dict[str, str]) -> dict[tuple[str, str], Document]:
	"""{person: their registration} of the staff and the campers."""
	group = add_group(weeks[NIGHTS])
	places = {}
	for person, title, selection, cabin in SERVING:
		values = {"selection": selection, "is_staff": 1, "source": DESK, "cabin": cabins[cabin]}
		places[person] = add_registration(weeks[title].name, find_person(person), **values)

	campers = [(person, NIGHTS, cabin, level) for person, cabin, level in CAMPERS]
	campers += [(person, DAYS, "Pathfinders", None) for person, *_days in DAY_CAMPERS]
	for person, title, cabin, level in campers:
		week, attendee = weeks[title], find_person(person)
		places[person] = add_registration(
			week.name,
			attendee,
			selection=next(iter(get_fitting_selections(attendee, week.name)), None),
			source=CAMP_APP,
			group_reservation=group if person in BY_BUS else None,
			cabin=cabins.get(cabin),
			swim_level=level,
			swim_tested_on=level and add_days(getdate(), -2),
		)
	return places


def let_begin(weeks: dict[str, Document]) -> None:
	"""Move *weeks* to the days on which they run."""
	for week in weeks.values():
		days = {field: add_days(week.get(field), -DAYS_LATER) for field in ("start_date", "end_date")}
		week.db_set(days, update_modified=False)
		group = {"event": week.name}
		frappe.db.set_value(
			"Cmp Group Reservation", group, {"status": CLOSED, "release_on": days["start_date"]}
		)


def add_group(week: Document) -> str:
	name, leader = GROUP
	organization = {
		"doctype": "Cmp Organization",
		"organization_name": name,
		"organization_type": "Church",
		"email": f"hope@{SAMPLE_DOMAIN}",
	}
	group = {
		"doctype": "Cmp Group Reservation",
		"organization": frappe.get_doc(organization).insert(ignore_permissions=True).name,
		"event": week.name,
		"leader": find_person(leader),
		"travels_together": 1,
		"spots_held": len(BY_BUS),
	}
	return frappe.get_doc(group).insert(ignore_permissions=True).name


def add_schedules(weeks: dict[str, Document], cabins: dict[str, str]) -> None:
	for title, lines in ((NIGHTS, DAY), (DAYS, DAY_CAMP_DAY)):
		week = weeks[title]
		for day in get_days(getdate(week.start_date), getdate(week.end_date)):
			week.extend("schedule", [make_line(day, *line) for line in lines])
		if title == NIGHTS:
			week.extend("schedule", get_rotation(week, [cabins["Eagle"], cabins["Robin"]]))
			# The first day begins with the arrival, and the last one ends with the departure.
			first = datetime.combine(getdate(week.start_date), ARRIVAL)
			last = datetime.combine(getdate(week.end_date), DEPARTURE)
			week.schedule = [row for row in week.schedule if first <= get_datetime(row.start) <= last]
		week.save(ignore_permissions=True)


def make_line(
	day: date, start: str, end: str | None, description: str, audience: str, place: str, notes: str | None
) -> dict:
	return {
		"start": f"{day} {start}:00",
		"end": end and f"{day} {end}:00",
		"description": description,
		"audience": audience,
		"place": place,
		"notes": notes,
	}


def get_rotation(week: Document, cabins: list[str]) -> list[dict]:
	"""The lines of *cabins* that take turns at ACTIVITIES, as Fill Rotation would write them."""
	turns = [
		(day, start, end)
		for day in get_days(getdate(week.start_date), getdate(week.end_date))
		for start, end in BLOCKS
	]
	return [
		{
			**make_line(day, start, end, ACTIVITIES[(turn + number) % len(ACTIVITIES)], "Cabin", None, None),
			"cabin": cabin,
			"is_rotation": 1,
		}
		for turn, (day, start, end) in enumerate(turns)
		for number, cabin in enumerate(cabins)
	]


def add_forms(places: dict[tuple[str, str], Document]) -> None:
	"""A health form and the waivers for each camper who has none yet."""
	campers = [person for person, *_rest in (*CAMPERS, *DAY_CAMPERS)]
	has_one = [person for person, *_rest in FIRST_HEALTH_FORMS]
	forms = {
		person: HEALTH_FORMS.get(person, NOTHING)
		for person in campers
		if person not in (*has_one, *NO_HEALTH_FORM)
	}
	add_health_forms((person, answers, None, notes) for person, (answers, notes) in forms.items())
	for form in get_samples(RELEASE_WAIVER, MEDICAL_CONSENT):
		for person in campers:
			if person not in SIGNED_BEFORE:
				sign_form(form, places[person].attendee)
		if form.title == MEDICAL_CONSENT:
			sign_form(form, places[CONSENTED].attendee)


def add_stays(weeks: dict[str, Document], places: dict[tuple[str, str], Document]) -> None:
	"""Who came when, who is away for some hours, and who was never released."""
	first = datetime.combine(getdate(weeks[NIGHTS].start_date), ARRIVAL)
	here = [person for person, title, *_rest in SERVING if title == NIGHTS and person != NOT_ON_DUTY]
	here += [person for person, cabin, _level in CAMPERS if cabin]
	for number, person in enumerate(here):
		# One bus, one moment.
		minutes = 5 if person in BY_BUS else 10 + 2 * number
		stay = add_stay(places[person], first + timedelta(minutes=minutes))
		if person == AT_THE_DENTIST:
			release(stay, get_earlier_today(hours=1), "To the dentist. He comes back for the night.")

	yesterday, day_camp = add_days(getdate(), -1), weeks[DAYS]
	for number, (person, came_yesterday, came_today) in enumerate(DAY_CAMPERS):
		if came_yesterday:
			stay = add_stay(places[person], datetime.combine(yesterday, time(8, 30 + number)))
			if person != NOT_RELEASED:
				release(stay, datetime.combine(yesterday, time(16, number)))
		if came_today:
			add_stay(places[person], get_earlier_today(hours=3, minutes=-number), day_camp)
	counselor = next(person for person, title, *_rest in SERVING if title == DAYS)
	add_stay(places[counselor], get_earlier_today(hours=3, minutes=10))


def get_earlier_today(**before: int) -> datetime:
	"""The moment that lies *before* now, or midnight when that was yesterday."""
	now = now_datetime().replace(microsecond=0)
	return max(now - timedelta(**before), datetime.combine(now.date(), time.min))


def add_stay(place: Document, moment: datetime, coded_week: Document | None = None) -> Document:
	"""Let the person of *place* arrive at *moment*. In *coded_week* their family gets a code, if the camp uses codes."""
	stay = frappe.new_doc(CHECK_IN)
	stay.save_by_code(
		registration=place.name,
		person=place.attendee,
		event=place.event,
		cabin=place.cabin,
		is_staff=place.is_staff,
		status=ON_SITE,
		arrived_on=moment,
		checked_in_by=get_login_users()["gate"],
		security_code=get_day_code(place.household) if coded_week and is_on(coded_week) else None,
	)
	return stay


def release(stay: Document, moment: datetime, notes: str | None = None) -> None:
	"""Let a child leave at *moment* with the first adult of their household."""
	household = frappe.db.get_value("Cmp Registration", stay.registration, "household")
	adult = frappe.db.get_value("Cmp Household", household, "primary_contact")
	stay.save_by_code(
		status=RELEASED,
		collected_at=moment,
		released_by=stay.checked_in_by,
		collected_by=adult,
		collected_by_name=frappe.db.get_value("Cmp Person", adult, "full_name"),
		notes=notes,
	)


def add_medicines(places: dict[tuple[str, str], Document]) -> None:
	"""What the nurse accepted on the first day, and each dose since then."""
	now = now_datetime()
	# On a full quarter of an hour, as a family writes it.
	late = (now - LATE_SINCE).replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
	for person, words, count in MEDICINES:
		place = places[person]
		if person == LATE:
			words = {**words, "other_time": late.time()}
		row = {"doctype": "Cmp Medication", "person": place.attendee, "route": "By Mouth", **words}
		row = frappe.get_doc(row).insert(ignore_permissions=True)
		week = get_weeks({place.event})[place.event]
		came = frappe.db.get_value(CHECK_IN, {"registration": place.name}, "arrived_on")
		slots = get_slots(row, week, get_days(getdate(came), add_days(getdate(came), 1)))
		copy = make_copy(
			frappe._dict(registration=place.name, person=place.attendee, event=place.event),
			row,
			status=ACCEPTED,
			first_dose_on=next(slot.due_on for slot in slots if slot.due_on > came),
			accepted_on=came + timedelta(minutes=5),
			accepted_by=get_login_users()["nurse"],
			**get_counts(count, None),
		)
		add_doses(copy, person, came)


def add_doses(medicine: str, person: tuple[str, str], came: datetime) -> None:
	"""Each dose of *medicine* that is an hour old, without the one that is late."""
	now = now_datetime()
	due = get_due(came, now - MARGIN, medication=medicine)
	if person == LATE:
		due.pop()
	missed = [slot for slot in due if person == MISSED_ONE and slot.due_on < now - MISSED_AFTER][-1:]
	for number, slot in enumerate(due):
		given = {
			"status": GIVEN,
			"given_on": slot.due_on + timedelta(minutes=3 + number % 5),
			"given_by": get_login_users()["nurse"],
			"count_used": slot.medicine.count_per_dose,
		}
		dose = insert_dose(
			medication=medicine,
			person=slot.person,
			registration=slot.registration,
			event=slot.event,
			medication_name=slot.medicine.medication_name,
			dose=slot.medicine.dose,
			dose_date=slot.day,
			pass_time=slot.pass_time,
			due_on=slot.due_on,
			dose_key=f"{medicine}|{slot.day}|{slot.pass_time}",
			**({"status": MISSED} if slot in missed else given),
		)
		if dose.given_by:
			# The MAR sheet shows the initials of who wrote it down.
			dose.db_set("owner", dose.given_by, update_modified=False)
	if due and due[0].medicine.count_per_dose:
		left = due[0].medicine.count_left - len(due)
		frappe.db.set_value("Cmp Medication", medicine, "count_left", left, update_modified=False)


def add_standing_orders() -> dict[str, str]:
	"""{medicine: its standing order}."""
	fields = ("medication_name", "dose", "route", "reason", "max_doses_per_day")
	orders = [
		frappe.get_doc({"doctype": "Cmp Standing Order", **dict(zip(fields, order, strict=True))})
		for order in STANDING_ORDERS
	]
	return {order.medication_name: order.insert(ignore_permissions=True).name for order in orders}


def add_visit(place: Document, orders: dict[str, str]) -> None:
	"""A camper who lies in the health center, and what she got there."""
	nurse, came = get_login_users()["nurse"], now_datetime() - timedelta(minutes=50)
	visit = {
		"doctype": "Cmp Health Visit",
		"person": place.attendee,
		"visit_on": came,
		"complaint": "Headache, and she feels cold.",
		"vitals": "Temperature 100.2 °F",
		"treatment": "Rest and water. Look again in an hour.",
		"parent_contacted": 1,
		"parent_contacted_on": came + timedelta(minutes=15),
		"parent_contact_notes": "Her mother asks for a call in the evening.",
	}
	visit = frappe.get_doc(visit).insert(ignore_permissions=True)
	visit.db_set("seen_by", nurse, update_modified=False)
	order = frappe.get_doc("Cmp Standing Order", orders["Acetaminophen"])
	dose = insert_dose(
		person=place.attendee,
		standing_order=order.name,
		medication_name=order.medication_name,
		dose=order.dose,
		registration=place.name,
		event=place.event,
		status=GIVEN,
		dose_date=getdate(came),
		given_on=came + timedelta(minutes=10),
		given_by=nurse,
		reason="Headache",
		health_visit=visit.name,
		dose_key=frappe.generate_hash(length=20),
	)
	dose.db_set("owner", nurse, update_modified=False)


def add_incident(place: Document) -> None:
	"""What Timothy Lystra reported yesterday, and the office has not looked at yet."""
	incident = {
		"doctype": "Cmp Incident",
		"incident_type": "Injury",
		"severity": "Minor",
		"occurred_on": datetime.combine(add_days(getdate(), -1), time(12, 50)),
		"event": place.event,
		"area": "Dining Hall",
		"persons": [{"person": place.attendee, "role": "Involved"}],
		"narrative": "He slipped on the wet steps of the dining hall and scraped his knee.",
		"action_taken": "I walked with him to the nurse, and told the kitchen about the steps.",
	}
	incident = frappe.get_doc(incident).insert(ignore_permissions=True)
	counselor = get_login_users()["counselor"]
	incident.db_set({"reported_by": counselor, "owner": counselor}, update_modified=False)


def add_decision(place: Document) -> None:
	"""What Timothy Lystra wrote down after the campfire. He reads it on the card of the camper, as its owner."""
	counselor = get_login_users()["counselor"]
	decision = {
		"doctype": "Cmp Decision",
		"person": place.attendee,
		"event": place.event,
		"registration": place.name,
		"decision_type": "Salvation",
		"decided_on": add_days(getdate(), -1),
		"counselor": frappe.db.get_value("Cmp Person", {"user": counselor}),
		"notes": "He asked Jesus to forgive him, and wants to read the Gospel of Mark at home.",
	}
	decision = frappe.get_doc(decision).insert(ignore_permissions=True)
	decision.db_set("owner", counselor, update_modified=False)
