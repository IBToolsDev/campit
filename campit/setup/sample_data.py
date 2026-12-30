# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A made-up camp to try Campit with, and Delete All Data, which empties the camp.

A later item adds its sample records with one function that create_sample_data calls, and its doctype with
one line in RECORD_TYPES. Don't backdate the `creation` of a sample record: it tells the sample from the
records that the camp added.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import NamingSeries
from frappe.utils import add_days, add_years, date_diff, get_datetime, getdate, now
from frappe.utils.background_jobs import is_job_enqueued

from campit.cmp_camp.audiences import SESSION
from campit.cmp_camp.consent import allow_texts, record
from campit.cmp_camp.derived import ADULT, CHILD, FINAL_GRADE, get_school_year_end
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	EMAIL,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_PROMOTIONS
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import CAMP_APP, DESK
from campit.cmp_camp.eligibility import get_fitting_selections, get_offered, get_refusal
from campit.cmp_camp.household import OTHER_ADULT, get_person
from campit.cmp_camp.readiness import save_summaries
from campit.cmp_camp.required_forms import NEEDS_CORRECTION, add_response
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import DETAILS, NO, REVIEWED
from campit.cmp_money.account import HOUSEHOLD, PAID, RECEIVED, get_balance
from campit.cmp_money.amounts import SIBLING, get_earlier, set_amounts
from campit.cmp_money.doctype.cmp_payment.cmp_payment import ONLINE
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import CLEARED, REQUESTED
from campit.payment_mode import is_online, is_paid
from campit.roles import grant_camp_access
from campit.setup.starter_forms import (
	MEDICAL_CONSENT,
	RELEASE_WAIVER,
	STAFF_AGREEMENT,
	STAFF_APPLICATION,
	STAFF_REFERENCE,
	add_forms,
	add_starter_forms,
)
from campit.web_app import get_camp

# No mail goes to this domain (setup/demo.py). Every sample address is in it.
SAMPLE_DOMAIN = "campit.example.com"
# One job at a time creates or deletes.
JOB_ID = "campit_sample_data"
# The time in which the sample data was made, kept in the database.
STARTED, ENDED = "campit_sample_start", "campit_sample_end"

# What Delete All Data empties, in the order in which it deletes.
RECORD_TYPES = (
	"Cmp Payment",
	"Cmp Message",
	"Cmp Communication Consent",
	"Cmp Form Response",
	"Cmp Medication Dose",
	"Cmp Health Visit",
	"Cmp Medication",
	"Cmp Health Profile",
	"Cmp Standing Order",
	"Cmp Incident",
	"Cmp Decision",
	"Cmp Check In",
	"Cmp Registration",
	"Cmp Group Reservation",
	"Cmp Session",
	"Cmp Cabin",
	"Cmp Question Set",
	"Cmp Organization",
	"Cmp Background Check",
	"Cmp Pickup Restriction",
	"Cmp Authorized Pickup",
	"Cmp Household",
	"Cmp Person",
)
# What it keeps: the camp's settings and starter lists.
KEPT_TYPES = (
	"Cmp Settings",
	"Cmp Relation Type",
	"Cmp Communication Purpose",
	"Cmp Background Check Type",
)

# The sample logins: role profile, first name, last name, age.
LOGINS = {
	"director": ("Camp Director", "Deborah", "Ephraim", 44),
	"nurse": ("Camp Nurse", "Luke", "Antioch", 38),
	"counselor": ("Camp Counselor", "Timothy", "Lystra", 20),
	"gate": ("Camp Gate Volunteer", "Nehemiah", "Susa", 67),
	"parent": ("Camp Family", "Jochebed", "Goshen", 36),
}
# Staff without a login.
STAFF = (("Dorcas", "Joppa", "Female", 58), ("Titus", "Crete", "Male", 23))

# Staff checks: the person, the type, the status, and how many days ago the result came.
STAFF_CHECKS = (
	(("Timothy", "Lystra"), "Background Check", CLEARED, 90),
	(("Timothy", "Lystra"), "Child Protection Training", CLEARED, 60),
	(("Dorcas", "Joppa"), "Background Check", CLEARED, 710),
	(("Dorcas", "Joppa"), "Child Protection Training", CLEARED, 400),
	(("Titus", "Crete"), "Background Check", REQUESTED, None),
)
# Who serves in how many of the first camp weeks. The checks of Timothy are current, and those of Titus are not.
SERVING = ((("Timothy", "Lystra"), 2), (("Titus", "Crete"), 1))
# Applications: the applicant, the stage, the answers, and the referees with what each one wrote, if they did.
APPLICATIONS = (
	(
		("Timothy", "Lystra"),
		"Hired",
		(
			"I was a camper for six summers, and I help with the children at my church.",
			"The first two weeks",
			"Grace Chapel",
			"My grandmother read the Bible with me. At camp I asked Jesus to forgive me, and I want to live for him.",
			"1",
		),
		(
			(
				("Paul", "Tarsus", "My pastor"),
				("Ten years, from church", "He is patient, and the children trust him.", "No", None, "Yes"),
			),
			(
				("Priscilla", "Ephesus", "She leads our youth group"),
				("Four years", "He listens first. He keeps the rules of our group.", "No", None, "Yes"),
			),
		),
	),
	(
		("Martha", "Bethany"),
		"Interview",
		(
			"I teach kindergarten, and I cooked at a retreat once.",
			"All of June",
			"Grace Chapel",
			"A friend took me to church three years ago. I read the Gospel of John and believed.",
			"1",
		),
		(
			(
				("Phoebe", "Corinth", "We teach at the same school"),
				("Three years, from work", "She is calm with a loud class.", "No", None, "Yes"),
			),
			(("Philemon", "Colossae", "My neighbor"), None),
		),
	),
)

# People of the Bible, each with the name of their father, their people or a place for a last name. Where the Bible
# names no wife or child, another name of the Bible stands in.
#
# Households: family name, street, then the people, the primary contact first. An adult is
# (first name, last name, gender, role, relation to the contact, age) and a child has the school grade
# instead of the age. Kindergarten is grade 0.
HOUSEHOLDS = (
	(
		"Goshen",
		"14 Maple Lane",
		("Jochebed", "Goshen", "Female", ADULT, None, 36),
		("Amram", "Goshen", "Male", ADULT, "Husband", 38),
		("Miriam", "Goshen", "Female", CHILD, "Daughter", 5),
		("Aaron", "Goshen", "Male", CHILD, "Son", 2),
	),
	(
		"Ramah",
		"208 Birch Road",
		("Elkanah", "Ramah", "Male", ADULT, None, 42),
		("Hannah", "Ramah", "Female", ADULT, "Wife", 40),
		("Samuel", "Ramah", "Male", CHILD, "Son", 8),
		("Jemimah", "Ramah", "Female", CHILD, "Daughter", 6),
		("Joel", "Ramah", "Male", CHILD, "Son", 3),
	),
	(
		"Jerusalem",
		"5 Orchard Court",
		("Mary", "Jerusalem", "Female", ADULT, None, 39),
		("Mark", "Jerusalem", "Male", CHILD, "Son", 7),
	),
	(
		"Bethany",
		"77 Willow Street",
		("Lazarus", "Bethany", "Male", ADULT, None, 35),
		("Susanna", "Bethany", "Female", ADULT, "Wife", 34),
		("Martha", "Bethany", "Female", OTHER_ADULT, "Sister", 27),
		("Mary", "Bethany", "Female", CHILD, "Daughter", 4),
	),
	(
		"Bethlehem",
		"31 Chapel Hill",
		("Ruth", "Bethlehem", "Female", ADULT, None, 63),
		("Boaz", "Bethlehem", "Male", ADULT, "Husband", 66),
		("Jesse", "Bethlehem", "Male", CHILD, "Grandson", 4),
		("Abigail", "Bethlehem", "Female", CHILD, "Granddaughter", 9),
	),
	(
		"Haran",
		"9 Meadow View",
		("Bethuel", "Haran", "Male", ADULT, None, 47),
		("Rebekah", "Haran", "Female", CHILD, "Daughter", 12),
		("Laban", "Haran", "Male", CHILD, "Son", 8),
	),
	(
		"Beersheba",
		"120 River Bend",
		("Hagar", "Beersheba", "Female", ADULT, None, 33),
		("Ishmael", "Beersheba", "Male", CHILD, "Son", 6),
	),
	(
		"Hebron",
		"46 Cedar Avenue",
		("Abraham", "Hebron", "Male", ADULT, None, 36),
		("Sarah", "Hebron", "Female", ADULT, "Wife", 32),
		# The child of Hagar Beersheba too: the same person, in two households.
		("Ishmael", "Beersheba", "Male", CHILD, "Son", 6),
		("Isaac", "Hebron", "Male", CHILD, "Son", 1),
	),
	(
		"Kadesh",
		"18 Lakeside Drive",
		("Caleb", "Kadesh", "Male", ADULT, None, 45),
		("Tirzah", "Kadesh", "Female", ADULT, "Wife", 44),
		("Achsah", "Kadesh", "Female", CHILD, "Daughter", 10),
		("Othniel", "Kadesh", "Male", CHILD, "Son", 7),
	),
	(
		"Judea",
		"3 Quarry Road",
		("Zechariah", "Judea", "Male", ADULT, None, 30),
		("Elizabeth", "Judea", "Female", ADULT, "Wife", 29),
		("John", "Judea", "Male", CHILD, "Son", 0),
	),
)

# Who else may collect the children of a household: its name, theirs, the relation, and how many days that counts.
PICKUPS = (("Goshen", "Shiphrah Goshen", "Family Friend", None), ("Ramah", "Eli Shiloh", "Neighbor", 60))
# The child, and who must not collect them.
RESTRICTION = (("Mark", "Jerusalem"), "Herod Antipas", "Tall, with a gray beard. Call the director.")

# Camp weeks: title, type, days from today, nights, the first and the last grade, places, price, deposit. A free
# camp shows no price. They show once it turns payments on, and so do the payments.
SESSIONS = (
	("Junior Week", "Resident Week", 30, 5, "Grade 3", "Grade 5", 60, 320, 100),
	("Middle School Week", "Resident Week", 37, 5, "Grade 6", "Grade 8", 60, 340, 100),
	("Teen Week", "Resident Week", 44, 5, "Grade 9", "Grade 12", 40, 360, 100),
	("Canoe Trip", "Weekend", 51, 2, "Grade 4", "Grade 12", 4, 90, 0),
)
# The office approves everyone who comes to this one, and has not looked at the last child yet.
NEEDS_APPROVAL = "Canoe Trip"
# The church group: its camp week, the places that it holds, and how many of the children come with it.
GROUP = (1, 12, 2)
# Nobody comes to these yet, so whoever tries the camp app can sign a child up.
OPEN_SESSIONS = (
	("Day Camp 1", "Day Camp Week", 58, 4, "Kindergarten", "Grade 5", 30, 150, 0),
	("Day Camp 2", "Day Camp Week", 65, 4, "Kindergarten", "Grade 5", 30, 150, 0),
)
EXTRA_PRICE = 15
SIBLING_DISCOUNT = 30
CANCELLATION_FEE = 50
# Each family has paid for everything, but the family of the sample parent still owes, and one paid too much.
OWES, PAID_TOO_MUCH = "Goshen", "Kadesh"
FIRST_CHECK = 1041
# The season before, 53 weeks before the first camp week of this one. Of its families these two did not come back.
DAYS_AGO = 341
LAST_HOUSEHOLDS = (
	(
		"Troas",
		"62 Mill Road",
		("Damaris", "Troas", "Female", ADULT, None, 37),
		("Eutychus", "Troas", "Male", CHILD, "Son", 4),
	),
	(
		"Midian",
		"15 Station Street",
		("Jethro", "Midian", "Male", ADULT, None, 48),
		("Zipporah", "Midian", "Female", CHILD, "Daughter", 11),
		# He has finished school since, so no camp week fits him any more.
		("Hobab", "Midian", "Male", CHILD, "Son", 13),
	),
)
# The youngest child of the sample parent is not back either, so the parent can try Register Again. His brother and his
# sister have places in this season.
NOT_BACK = ("Moses", "Goshen", "Male", 1)
# Its camp weeks: the title, the copy of it in this season, and the campers. Miriam, Mary, Rebekah and Achsah are
# back.
LAST_SESSIONS = (
	(
		"Day Camp",
		"Day Camp 1",
		(("Miriam", "Goshen"), ("Moses", "Goshen"), ("Mary", "Bethany"), ("Eutychus", "Troas")),
	),
	(
		"Teen Week",
		"Teen Week",
		(("Rebekah", "Haran"), ("Achsah", "Kadesh"), ("Zipporah", "Midian"), ("Hobab", "Midian")),
	),
)
# How long before it the families paid for it.
LAST_PAID_DAYS = 20
LAST_INCIDENT = {
	"incident_type": "Injury",
	"severity": "Minor",
	"area": "Playground",
	"narrative": "Eutychus fell off the swing and scraped his knee. He cried a little, and then he played on.",
	"action_taken": "We washed his knee and put a bandage on it. His mother heard of it when she came for him.",
}
# As many more children than the Canoe Trip has places want to come. They are on its waitlist.
MOST_WAITING = 2
# Health forms: the child, what the family typed, a medicine, and what the nurse wrote for staff. Without that the
# form waits for the nurse.
HEALTH_FORMS = (
	(
		("Joel", "Ramah"),
		{"food_allergies": "Peanuts and tree nuts", "allergy_severity": "Severe", "needs_epinephrine": "Yes"},
		None,
		{"staff_note": "Sits at the nut-free table. Knows how to say no to a snack."},
	),
	(
		("Jemimah", "Ramah"),
		{"diet": "Vegetarian"},
		# The gate sends her family to the nurse, who has not accepted it yet.
		{
			"medication_name": "Loratadine",
			"dose": "1 tablet, 10 mg",
			"route": "By Mouth",
			"reason": "Hay fever",
			"at_breakfast": 1,
		},
		{"staff_note": None},
	),
	(
		("Miriam", "Goshen"),
		{"conditions": "Asthma, mostly in cold air", "activity_limits": "No long runs in cold weather"},
		{
			"medication_name": "Albuterol Inhaler",
			"dose": "2 puffs",
			"route": "Inhaled",
			"reason": "Asthma",
			"is_prn": 1,
			"prn_instructions": "When she coughs or breathes fast",
			"self_carry": 1,
		},
		{
			"staff_note": "Let her rest when she coughs, and walk with her to the nurse.",
			"staff_activity_limits": "No long runs in cold weather",
		},
	),
	(
		("Mark", "Jerusalem"),
		{"allergies": "Bee stings", "allergy_severity": "Mild", "needs_epinephrine": "No"},
		{
			"medication_name": "Cetirizine",
			"dose": "1 tablet, 10 mg",
			"route": "By Mouth",
			"reason": "Pollen",
			"at_breakfast": 1,
		},
		None,
	),
)
QUESTIONS = (
	{
		"label": "Shirt size",
		"question_type": "Select",
		"options": "Youth Small\nYouth Medium\nYouth Large\nAdult Small\nAdult Medium\nAdult Large",
		"is_required": 1,
	},
	{"label": "Has your child been to camp before?", "question_type": "Check"},
)


def get_sample_email(first_name: str, last_name: str) -> str:
	return f"{first_name}.{last_name}@{SAMPLE_DOMAIN}".lower()


def get_login_emails() -> dict[str, str]:
	"""{login: email address} of the sample logins."""
	return {login: get_sample_email(first, last) for login, (_profile, first, last, _age) in LOGINS.items()}


def get_login_users() -> dict[str, str]:
	"""{login: user} of the sample logins that exist. Before Frappe 17 the ID of a user is their email address."""
	emails = get_login_emails()
	rows = frappe.get_all("User", filters={"email": ("in", list(emails.values()))}, fields=["email", "name"])
	users = {row.email: row.name for row in rows}
	return {login: users[email] for login, email in emails.items() if email in users}


def has_sample_data() -> bool:
	return bool(frappe.db.get_global(STARTED))


def has_online_payment() -> bool:
	"""True once a family has paid online, and then nothing is deleted."""
	return bool(frappe.db.exists("Cmp Payment", {"payment_method": ONLINE, "status": ("in", RECEIVED)}))


def refuse_after_online_payment() -> None:
	if has_online_payment():
		frappe.throw(_("A family has paid online, so Campit deletes nothing."))


def create_sample_data() -> None:
	"""Make the sample camp. A second run changes nothing."""
	if has_sample_data():
		return

	started = now()
	show_progress(10, _("Adding the sample camp"))
	frappe.flags.campit_sample = True
	try:
		add_records()
	finally:
		frappe.flags.campit_sample = False
	frappe.db.set_global(STARTED, started)
	frappe.db.set_global(ENDED, now())
	show_progress(100, _("Adding the sample camp"))


def add_records() -> None:
	# Imported late, because it makes its records with the functions of this module.
	from campit.setup.sample_camp_days import add_camp_days

	add_logins()
	show_progress(40, _("Adding the sample camp"))
	children = add_households(HOUSEHOLDS)
	add_pickups()
	add_consents()
	add_staff()
	add_staff_checks(STAFF_CHECKS)
	add_applications()
	sessions = add_sessions()
	group = add_group(sessions[GROUP[0]])
	add_registrations(sessions, children, group)
	places = add_places(sessions)
	add_last_season()
	add_payments(children)
	add_health_forms(HEALTH_FORMS)
	add_signatures(children)
	add_staff_agreement(places[0])
	# The sample forms came into use after the registrations.
	save_summaries({"event": ("in", sessions)})
	add_message(sessions[0])
	add_camp_days()


def add_logins() -> None:
	"""The five sample logins and the person of each. None has a password."""
	users = get_login_users()
	for login, (profile, first_name, last_name, age) in LOGINS.items():
		if login not in users:
			user = {
				"doctype": "User",
				"email": get_sample_email(first_name, last_name),
				"first_name": first_name,
				"last_name": last_name,
				"send_welcome_email": 0,
				# Many visitors of a demo site share one login.
				"simultaneous_sessions": 100,
			}
			users[login] = frappe.get_doc(user).insert(ignore_permissions=True).name
			grant_camp_access(users[login], profile)
		# The parent is in a household, which adds the person.
		if login != "parent":
			gender = "Female" if login == "director" else "Male"
			add_person(first_name, last_name, gender, age=age, user=users[login])


def add_staff() -> None:
	for first_name, last_name, gender, age in STAFF:
		add_person(first_name, last_name, gender, age=age)


def add_households(households: Iterable[tuple]) -> list[str]:
	"""Make *households*, each as in HOUSEHOLDS, with their people. Returns the children."""
	people, children = {}, []
	parent = get_login_users()["parent"]
	relations = set(frappe.get_all("Cmp Relation Type", pluck="name"))
	for number, (family_name, street, *members) in enumerate(households):
		rows = []
		for first_name, last_name, gender, role, relation, years in members:
			key = (first_name, last_name)
			if key not in people:
				values = {"age": years}
				if role == CHILD:
					values = {"grade": years}
				elif get_sample_email(*key) == get_login_emails()["parent"]:
					values["user"] = parent
				people[key] = add_person(first_name, last_name, gender, **values)
				if role == CHILD:
					children.append(people[key])
			row = {"member": people[key], "household_role": role}
			if relation in relations:
				row["relationship_to_primary_contact"] = relation
			rows.append(row)

		household = {
			"doctype": "Cmp Household",
			"family_name": family_name,
			"primary_contact": rows[0]["member"],
			"members": rows,
			"address_line1": street,
			"city": "Pine Hollow",
			"pincode": f"4400{number}",
		}
		frappe.get_doc(household).insert(ignore_permissions=True)
	return children


def add_pickups() -> None:
	"""Two people who may collect the children of others, and one who must not collect a child."""
	relations = set(frappe.get_all("Cmp Relation Type", pluck="name"))
	for family_name, person_name, relation, days in PICKUPS:
		pickup = {
			"doctype": "Cmp Authorized Pickup",
			"family": get_newest("Cmp Household", family_name=family_name),
			"person_name": person_name,
			"relationship": relation if relation in relations else None,
			"phone": "555-0180",
			"valid_until": days and add_days(getdate(), days),
		}
		frappe.get_doc(pickup).insert(ignore_permissions=True)

	(first_name, last_name), restricted_name, description = RESTRICTION
	restriction = {
		"doctype": "Cmp Pickup Restriction",
		"child": get_newest("Cmp Person", first_name=first_name, last_name=last_name),
		"restricted_name": restricted_name,
		"description": description,
		"reason": _("A made-up court order, to try Campit with."),
	}
	frappe.get_doc(restriction).insert(ignore_permissions=True)


def get_newest(doctype: str, **filters: str) -> str:
	"""The one that was just made, also when the camp has its own with this name."""
	return frappe.db.get_value(doctype, filters, order_by="creation desc")


def add_staff_checks(checks: Iterable[tuple]) -> None:
	"""*checks* of people on the staff, each as in STAFF_CHECKS. A type that the camp has deleted is left out."""
	for (first_name, last_name), check_type, status, days in checks:
		if frappe.db.exists("Cmp Background Check Type", check_type):
			check = {
				"doctype": "Cmp Background Check",
				"person": get_newest("Cmp Person", first_name=first_name, last_name=last_name),
				"check_type": check_type,
				"status": status,
				"completed_on": days and add_days(getdate(), -days),
			}
			frappe.get_doc(check).insert(ignore_permissions=True)


def add_consents() -> None:
	"""The parent with a login wants texts, but no email about offers."""
	parent = get_person(get_login_users()["parent"])
	allow_texts(parent)
	record(parent, EMAIL, CAMP_PROMOTIONS, WITHDRAWN, CAMP_APP)


def add_sessions() -> list[str]:
	"""Make the camp weeks with the questions that they ask. Returns those to which the children come."""
	sessions = []
	form = {"doctype": "Cmp Question Set", "title": "Camper Questions", "questions": QUESTIONS}
	form = frappe.get_doc(form).insert(ignore_permissions=True)
	for values in (*SESSIONS, *OPEN_SESSIONS):
		title, session_type, in_days, nights, min_grade, max_grade, capacity, price, deposit = values
		start = add_days(getdate(), in_days)
		session = {
			"doctype": "Cmp Session",
			"title": title,
			"description": _("A made-up camp week to try Campit with. Nobody really goes."),
			"session_type": session_type,
			"start_date": start,
			"end_date": add_days(start, nights),
			"min_grade": min_grade,
			"max_grade": max_grade,
			"capacity": capacity,
			"question_set": form.name,
			"sign_up_requires_approval": title == NEEDS_APPROVAL,
			"publish": 1,
			"deposit_amount": deposit,
			"cancellation_fee": CANCELLATION_FEE,
			"discounts": [{"kind": SIBLING, "amount": SIBLING_DISCOUNT}],
		}
		session = frappe.get_doc(session)
		session.add_preset_rows()
		if not get_offered(session):
			session.append("selections", {"selection": _("Camper")})
		for row in session.selections:
			row.price = 0 if row.is_staff else price
		for row in session.items:
			row.price = EXTRA_PRICE
		sessions.append(session.insert(ignore_permissions=True).name)
	return sessions[: len(SESSIONS)]


def add_last_season() -> None:
	"""Two camp weeks of last season, for which each family has paid, with an incident that nobody has reviewed."""
	add_households(LAST_HOUSEHOLDS)
	first_name, last_name, gender, grade = NOT_BACK
	household = frappe.get_doc("Cmp Household", get_newest("Cmp Household", family_name=last_name))
	child = add_person(first_name, last_name, gender, grade=grade)
	household.append("members", {"member": child, "household_role": CHILD})
	household.save(ignore_permissions=True)

	start = add_days(getdate(), -DAYS_AGO)
	sessions = [
		add_past_session(f"{title} {start.year}", copy_title, start, campers)
		for title, copy_title, campers in LAST_SESSIONS
	]
	filters, prices = {"event": ("in", sessions)}, Counter()
	for row in frappe.get_all("Cmp Registration", filters=filters, fields=["household", "amount_due"]):
		prices[row.household] += row.amount_due
	for number, household in enumerate(sorted(prices), start=1):
		paid_on = add_days(start, -LAST_PAID_DAYS)
		add_check(household, prices[household], FIRST_CHECK - number, paid_on)

	incident = {
		"doctype": "Cmp Incident",
		"event": sessions[0],
		"occurred_on": f"{add_days(start, 2)} 14:30:00",
		"persons": [{"person": get_newest("Cmp Person", first_name="Eutychus", last_name="Troas")}],
		**LAST_INCIDENT,
	}
	frappe.get_doc(incident).insert(ignore_permissions=True)


def add_past_session(title: str, copy_title: str, start: date, campers: tuple) -> str:
	"""A camp week of *campers* that is over, from which the one with *copy_title* was copied. Returns its name.

	It is off the website, as nobody publishes a camp week that is over. The office lets each camper in with a reason,
	which does not stay.
	"""
	copy = frappe.get_doc("Cmp Session", get_newest("Cmp Session", title=copy_title))
	session = frappe.copy_doc(copy, ignore_no_copy=False)
	end = add_days(start, date_diff(copy.end_date, copy.start_date))
	session.update({"title": title, "start_date": start, "end_date": end})
	session.insert(ignore_permissions=True)
	copy.db_set("copied_from", session.name, update_modified=False)
	for first_name, last_name in campers:
		registration = add_registration(
			session.name,
			get_newest("Cmp Person", first_name=first_name, last_name=last_name),
			selection=get_offered(session)[0],
			source=DESK,
			answers=[{"question": "shirt_size", "answer": "Youth Medium"}],
			override_reason="Sample",
		)
		registration.db_set({"override_reason": None, "overridden_by": None}, update_modified=False)
	return session.name


def add_group(session: str) -> str:
	"""Hold places for the church of the sample parent, who leads the group."""
	organization = {
		"doctype": "Cmp Organization",
		"organization_name": "Grace Chapel",
		"organization_type": "Church",
		"email": f"office@{SAMPLE_DOMAIN}",
	}
	group = {
		"doctype": "Cmp Group Reservation",
		"organization": frappe.get_doc(organization).insert(ignore_permissions=True).name,
		"event": session,
		"leader": get_person(get_login_users()["parent"]),
		"spots_held": GROUP[1],
	}
	return frappe.get_doc(group).insert(ignore_permissions=True).name


def add_registrations(sessions: list[str], children: list[str], group: str) -> None:
	"""Each child in the camp weeks that fit."""
	for number, name in enumerate(sessions):
		session = frappe.get_cached_doc("Cmp Session", name)
		in_group = GROUP[2] if number == GROUP[0] else 0
		coming = [child for child in children if not get_refusal(child, name)]
		for place, child in enumerate(coming[: session.capacity + MOST_WAITING]):
			needs_approval = session.sign_up_requires_approval
			is_approved = not needs_approval or place < session.capacity - 1
			add_registration(
				name,
				child,
				selection=next(iter(get_fitting_selections(child, name)), None),
				# Nobody pays by card for a made-up place, and it would be held for an hour only.
				source=DESK if is_approved and is_online() else CAMP_APP,
				group_reservation=group if place < in_group else None,
				approved_by=frappe.session.user if needs_approval and is_approved else None,
				answers=[{"question": "shirt_size", "answer": "Adult Small"}],
			)


def add_places(sessions: list[str]) -> list[Document]:
	"""The places of SERVING on the staff, as counselors."""
	return [
		add_registration(
			session,
			get_newest("Cmp Person", first_name=first_name, last_name=last_name),
			selection=get_offered(frappe.get_cached_doc("Cmp Session", session), is_staff=True)[0],
			source=DESK,
			is_staff=1,
		)
		for (first_name, last_name), count in SERVING
		for session in sessions[:count]
	]


def add_registration(session: str, attendee: str, **values) -> Document:
	registration = {"doctype": "Cmp Registration", "event": session, "attendee": attendee, **values}
	registration = frappe.get_doc(registration)
	registration.flags.set_by_code = True
	registration.insert(ignore_permissions=True)
	if not is_paid():
		week = frappe.get_cached_doc("Cmp Session", session)
		set_amounts(registration, week, get_earlier(registration, week))
		registration.save_by_code()
	return registration


def add_payments(children: list[str]) -> None:
	"""A check of each family that owes something for one of the *children*."""
	filters = {"attendee": ("in", children)}
	names = frappe.get_all("Cmp Registration", filters=filters, pluck="household", distinct=True)
	households = frappe.get_all(
		"Cmp Household", filters={"name": ("in", names)}, fields=["name", "family_name"], order_by="name"
	)
	for number, household in enumerate(households):
		owed = get_balance(HOUSEHOLD, household.name).balance
		if not owed:
			continue
		# The deposit of one camp week, and a check of 50 too much.
		amount = {OWES: SESSIONS[0][-1], PAID_TOO_MUCH: owed + 50}.get(household.family_name, owed)
		add_check(household.name, amount, FIRST_CHECK + number, getdate())


def add_check(household: str, amount: float, number: int, received_on: date) -> None:
	frappe.new_doc("Cmp Payment").save_by_code(
		household=household,
		amount=amount,
		payment_method="Check",
		transaction_reference=str(number),
		received_on=received_on,
		status=PAID,
	)


def add_applications() -> None:
	"""Two applications with their references, unless the camp has its own questions, which no made-up answer fits."""
	forms = {form.title: form for form in get_samples(STAFF_APPLICATION, STAFF_REFERENCE)}
	if len(forms) < 2:
		return
	for form in forms.values():
		take_into_use(form)
	for (first_name, last_name), stage, answers, referees in APPLICATIONS:
		application = add_answers(
			forms[STAFF_APPLICATION],
			answers,
			first_name=first_name,
			last_name=last_name,
			person=get_newest("Cmp Person", first_name=first_name, last_name=last_name),
			stage=stage,
		)
		for (first, last, relationship), written in referees:
			add_answers(
				forms[STAFF_REFERENCE],
				written or (),
				first_name=first,
				last_name=last,
				application=application,
				relationship=relationship,
				requested_on=now(),
				# Nobody wrote to them, so there is no key and Campit sends no reminder.
				reminded_on=getdate(),
				status="New" if written else "Requested",
			)


def add_answers(form: Document, answers: tuple[str | None, ...], **values) -> str:
	"""Store a response with *answers* to the questions of *form*, in their order. Returns its name."""
	rows = [
		{"question": question.fieldname, "answer": answer}
		for question, answer in zip(form.questions, answers, strict=False)
		if answer
	]
	response = {"doctype": "Cmp Form Response", "question_set": form.name, "answers": rows, **values}
	response = frappe.get_doc(response)
	response.email = get_sample_email(response.first_name, response.last_name)
	response.flags.set_by_code = True
	return response.insert(ignore_permissions=True).name


def get_samples(*titles: str) -> list[Document]:
	"""The starter forms with *titles*, without those that the camp has changed or uses already: these get no made-up
	response.
	"""
	add_forms(titles)
	samples = {"is_sample": 1, "version": 1, "title": ("in", titles)}
	names = frappe.get_all("Cmp Question Set", filters=samples, pluck="name")
	return [frappe.get_doc("Cmp Question Set", name) for name in names]


def take_into_use(form: Document) -> None:
	"""Not through a save, after which the text would count as the camp's own."""
	form.db_set("is_active", 1, update_modified=False)


def add_health_forms(forms: Iterable[tuple]) -> None:
	"""*forms*, each as in HEALTH_FORMS."""
	nurse = get_login_users()["nurse"]
	for (first_name, last_name), answers, medicine, notes in forms:
		person = get_newest("Cmp Person", first_name=first_name, last_name=last_name)
		if medicine:
			medicine = {"doctype": "Cmp Medication", "person": person, **medicine}
			frappe.get_doc(medicine).insert(ignore_permissions=True)
		profile = {
			"doctype": "Cmp Health Profile",
			"person": person,
			**{question: NO for question, details in DETAILS.items() if not answers.keys() & set(details)},
			"takes_medications": "Yes" if medicine else NO,
			"otc_permission": "Yes",
			"immunizations_up_to_date": "Yes",
			**answers,
			"emergency_contact_name": f"Grandmother {last_name}",
			"emergency_contact_phone": "555-0190",
			"confirmed_by_family_on": getdate(),
		}
		profile = frappe.get_doc(profile).insert(ignore_permissions=True)
		if notes:
			profile.set_review({"review_status": REVIEWED, **notes}, nurse)
			profile.save(ignore_permissions=True)


def add_signatures(children: list[str]) -> None:
	"""The release waiver of each child who has a place, and most of the medical consents.

	The first child is one of the sample parent, whom the office asks to sign the release waiver again.
	"""
	for form in get_samples(RELEASE_WAIVER, MEDICAL_CONSENT):
		take_into_use(form)
		for number, child in enumerate(children):
			if form.title == MEDICAL_CONSENT and number % 3 == 0:
				continue
			wrong = {}
			if number == 0:
				note = _("Please type your full name, not only your initials.")
				wrong = {"signer_name": "JG", "status": NEEDS_CORRECTION, "correction_note": note}
			sign_form(form, child, **wrong)


def sign_form(form: Document, child: str, **values) -> None:
	"""The first adult of the household signs *form* for a *child* who has a place."""
	filters = {"attendee": child, "status": CONFIRMED, "event.end_date": (">=", getdate())}
	if not (names := frappe.get_all("Cmp Registration", filters=filters, pluck="name", limit=1)):
		return
	household = frappe.db.get_value("Cmp Household Member", {"member": child}, "parent")
	signer = frappe.db.get_value("Cmp Household", household, "primary_contact")
	registration = frappe.get_doc("Cmp Registration", names[0])
	add_response(form, registration, **{**get_signature(form, signer), **values})


def add_staff_agreement(place: Document) -> None:
	for form in get_samples(STAFF_AGREEMENT):
		take_into_use(form)
		add_response(form, place, **get_signature(form, place.attendee))


def get_signature(form: Document, signer: str) -> dict:
	return {
		"person": signer,
		"signer_name": frappe.db.get_value("Cmp Person", signer, "full_name"),
		"agreed": 1,
		"signed_on": now(),
		"agreement_text": form.body,
		"agreement_version": form.version,
		"status": "Processed",
	}


def add_message(session: str) -> None:
	"""A draft for the families of the first camp week."""
	message = {
		"doctype": "Cmp Message",
		"send_to": SESSION,
		"event": session,
		"subject": _("What to bring to camp"),
		"message": _(
			"<p>Hello {{ first_name }},</p><p>Camp starts soon. Please bring a sleeping bag, a towel, a Bible and a water bottle, with your name on each.</p>"
		),
	}
	frappe.get_doc(message).insert(ignore_permissions=True)


def add_person(
	first_name: str,
	last_name: str,
	gender: str,
	age: int | None = None,
	grade: int | None = None,
	user: str | None = None,
) -> str:
	"""A sample person, born so that the age counted from today, or the school grade, fits."""
	# Not everyone has a birthday today.
	days_past = sum(ord(letter) for letter in first_name + last_name) % 300
	values = {
		"doctype": "Cmp Person",
		"first_name": first_name,
		"last_name": last_name,
		"gender": gender,
		"birth_date": add_days(add_years(getdate(), -(age if grade is None else grade + 5)), -days_past),
		"user": user,
	}
	if grade is None:
		values["primary_email"] = get_sample_email(first_name, last_name)
		values["primary_phone"] = f"555-01{days_past % 100:02}"
	else:
		values["graduation_year"] = get_school_year_end(getdate()) + FINAL_GRADE - grade
	return frappe.get_doc(values).insert(ignore_permissions=True).name


def delete_all_data() -> None:
	"""Empty every record type of RECORD_TYPES, the camp's own records too, with every trace of them, and
	remove the sample logins. The next person is CPER-0001. Records of other apps stay.
	"""
	refuse_after_online_payment()
	title = _("Deleting all data")
	show_progress(10, title)
	delete_communications()
	delete_imports()
	delete_documents("ToDo", {"reference_type": ("in", RECORD_TYPES)})
	delete_documents("File", {"attached_to_doctype": ("in", RECORD_TYPES)})
	for number, doctype in enumerate(RECORD_TYPES):
		show_progress(20 + 50 * number // len(RECORD_TYPES), title)
		delete_documents(doctype)
	show_progress(70, title)
	delete_logins()
	delete_traces()
	for doctype in RECORD_TYPES:
		reset_series(doctype)
	# The settings stay, so the camp has the starter forms of its type again.
	add_starter_forms()
	for key in (STARTED, ENDED):
		frappe.defaults.clear_default(key=key, parent="__global")
	show_progress(100, title)


def delete_documents(doctype: str, filters: dict | None = None) -> None:
	for name in frappe.get_all(doctype, filters=filters, pluck="name", order_by="name desc"):
		deleted_at = now()
		frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)
		# Frappe's note that someone deleted it.
		note = {"comment_type": "Deleted", "reference_doctype": doctype, "subject": f"{_(doctype)} {name}"}
		frappe.db.delete("Comment", {**note, "creation": (">=", deleted_at)})


def delete_communications() -> None:
	"""Delete the messages about the records. Mail of an email account or about another record stays, and
	loses only its link to them.
	"""
	about = {"link_doctype": ("in", RECORD_TYPES), "parenttype": "Communication"}
	names = set(frappe.get_all("Communication Link", filters=about, pluck="parent"))
	names.update(
		frappe.get_all("Communication", filters={"reference_doctype": ("in", RECORD_TYPES)}, pluck="name")
	)
	frappe.db.delete("Communication Link", about)
	for name in names:
		message = frappe.get_doc("Communication", name)
		is_ours = message.reference_doctype in RECORD_TYPES
		has_other = message.email_account or frappe.db.exists("Communication Link", {"parent": name})
		if not has_other and (is_ours or not message.reference_doctype):
			delete_documents("Communication", {"name": name})
		elif is_ours:
			message.db_set({"reference_doctype": None, "reference_name": None}, update_modified=False)


def delete_imports() -> None:
	"""Delete the imports of camp records with their logs and spreadsheets, which hold names and birth dates."""
	imports = frappe.get_all("Data Import", filters={"reference_doctype": ("in", RECORD_TYPES)}, pluck="name")
	delete_documents("File", {"attached_to_doctype": "Data Import", "attached_to_name": ("in", imports)})
	delete_documents("Data Import", {"name": ("in", imports)})


def delete_logins() -> None:
	"""Delete the sample logins with what Frappe keeps about each. No other user changes."""
	# What an address did before its user was deleted by hand goes too.
	names = [*get_login_emails().values(), *get_login_users().values()]
	users = frappe.get_all("User", filters={"name": ("in", names)}, fields=["name", "creation"])
	for user in users:
		# Deleting a User keeps its settings in Deleted Document and only unlinks its Contact.
		delete_documents("Notification Settings", {"name": user.name})
		# Frappe deletes the user's own menus with the user, and would keep a copy.
		delete_documents("Dock", {"user": user.name})
		delete_documents("Custom Sidebar", {"user": user.name})
		# An older Contact with that address is not ours.
		delete_documents("Contact", {"user": user.name, "creation": (">=", user.creation)})
	delete_documents("File", {"attached_to_doctype": "User", "attached_to_name": ("in", names)})
	delete_documents("User", {"name": ("in", names)})
	end_sessions(names)
	for name in names:
		frappe.defaults.clear_default(parent=name)

	for doctype, filters in (
		("Activity Log", {"user": ("in", names)}),
		("Access Log", {"user": ("in", names)}),
		("View Log", {"viewed_by": ("in", names)}),
		("Route History", {"user": ("in", names)}),
		("Notification Log", {"for_user": ("in", names)}),
		("Permission Log", {"for_doctype": "User", "for_document": ("in", names)}),
		("Version", {"ref_doctype": "User", "docname": ("in", names)}),
		("Comment", {"reference_doctype": "User", "reference_name": ("in", names)}),
		("Deleted Document", {"deleted_doctype": "User", "deleted_name": ("in", names)}),
	):
		delete_rows(doctype, filters)


def end_sessions(users: list[str]) -> None:
	"""Sign *users* out. Frappe would do it when a user of the same name is made again, and commit half of the
	sample camp."""
	signed_in = {"user": ("in", users)}
	if sessions := frappe.db.get_values("Sessions", signed_in, "sid", order_by="sid", pluck=True):
		frappe.db.delete("Sessions", signed_in)
		frappe.cache.hdel("session", sessions)


def delete_rows(doctype: str, filters: dict) -> None:
	"""Delete what Frappe keeps in *doctype*, without a copy."""
	if not frappe.get_meta(doctype).is_virtual:
		frappe.db.delete(doctype, filters)
		return
	# Frappe 17 keeps its logs in a database of their own, and lists 20 of them at a time.
	while names := frappe.get_all(doctype, filters=filters, pluck="name"):
		for name in names:
			frappe.get_doc(doctype, name).delete()


def delete_traces() -> None:
	"""Delete the rows that other tables keep about the emptied record types, and the queued emails."""
	for doctype, field in (
		("Version", "ref_doctype"),
		("Comment", "reference_doctype"),
		("View Log", "reference_doctype"),
		("Access Log", "export_from"),
		("Activity Log", "reference_doctype"),
		("Notification Log", "document_type"),
		("DocShare", "share_doctype"),
		("Deleted Document", "deleted_doctype"),
		("Document Follow", "ref_doctype"),
		("Document Share Key", "reference_doctype"),
		("Tag Link", "document_type"),
		("Milestone", "reference_type"),
		("Permission Log", "for_doctype"),
		("Permission Log", "reference_type"),
		("User Permission", "allow"),
		("Email Unsubscribe", "reference_doctype"),
		("Reminder", "reminder_doctype"),
		# The link of a Contact or an Address, which itself stays.
		("Dynamic Link", "link_doctype"),
	):
		delete_rows(doctype, {field: ("in", RECORD_TYPES)})

	queued = set(
		frappe.get_all("Email Queue", filters={"reference_doctype": ("in", RECORD_TYPES)}, pluck="name")
	)
	sample = {"recipient": ("like", f"%@{SAMPLE_DOMAIN}")}
	queued.update(frappe.get_all("Email Queue Recipient", filters=sample, pluck="parent"))
	if queued:
		frappe.db.delete("Email Queue Recipient", {"parent": ("in", list(queued))})
		frappe.db.delete("Email Queue", {"name": ("in", list(queued))})


def reset_series(doctype: str) -> None:
	"""Number the next record of *doctype* from 1 again."""
	autoname = frappe.get_meta(doctype).autoname or ""
	if ".#" in autoname:
		frappe.db.delete("Series", {"name": NamingSeries(autoname).get_prefix()})


def is_sample(doctype: str, name: str) -> bool:
	"""True for a record that came with the sample camp."""
	if not has_sample_data():
		return False
	started, ended = (get_datetime(frappe.db.get_global(key)) for key in (STARTED, ENDED))
	return started <= frappe.db.get_value(doctype, name, "creation") <= ended


def get_own_counts() -> list[dict]:
	"""[{label, count}] of the records that are not sample data, which Delete All Data takes too."""
	sample_times = None
	if has_sample_data():
		sample_times = [
			["creation", "<", frappe.db.get_global(STARTED)],
			["creation", ">", frappe.db.get_global(ENDED)],
		]
	# A starter form whose text is still Campit's comes back by itself.
	unchanged = frappe.get_all("Cmp Question Set", filters={"is_sample": 1, "version": 1}, pluck="name")
	counts = []
	for doctype in reversed(RECORD_TYPES):
		filters = {"name": ("not in", unchanged)} if doctype == "Cmp Question Set" else None
		if found := frappe.get_all(doctype, filters=filters, or_filters=sample_times, pluck="name"):
			counts.append({"label": _(doctype), "count": len(found)})
	return counts


def show_progress(percent: int, title: str) -> None:
	frappe.publish_progress(percent, title=title)


def start_job(method: str) -> None:
	"""Run *method* in the background, unless a create or delete runs already."""
	if is_job_enqueued(JOB_ID):
		frappe.throw(_("Campit is busy with the sample data. Please wait until it is done."))
	frappe.enqueue(method, queue="long", job_id=JOB_ID, deduplicate=True, enqueue_after_commit=True)


@frappe.whitelist(methods=["GET"])
def get_sample_data() -> dict:
	"""What the Sample Data card on camp-setup shows."""
	frappe.only_for("System Manager")
	users, own_counts = get_login_users(), get_own_counts()
	return {
		"is_added": has_sample_data(),
		"is_running": is_job_enqueued(JOB_ID),
		"has_records": bool(own_counts),
		"own_counts": own_counts,
		"camp_name": get_camp()["name"],
		"logins": [
			{"profile": _(LOGINS[login][0]), "email": email, "user": users[login]}
			for login, email in get_login_emails().items()
			if login in users
		],
	}


@frappe.whitelist(methods=["POST"])
def add_sample_data() -> None:
	frappe.only_for("System Manager")
	start_job("campit.setup.sample_data.create_sample_data")


@frappe.whitelist(methods=["POST"])
def delete_data(camp_name: str) -> None:
	"""Delete All Data, after the user typed the name of the camp."""
	frappe.only_for("System Manager")
	refuse_after_online_payment()
	if camp_name.strip().casefold() != get_camp()["name"].strip().casefold():
		frappe.throw(_("Type the name of your camp exactly: {0}").format(get_camp()["name"]))
	start_job("campit.setup.sample_data.delete_all_data")
