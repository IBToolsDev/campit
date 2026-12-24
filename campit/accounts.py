# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Family accounts: how a guest gets one, and which person a user of the web app is."""

import unicodedata

import frappe
from frappe import _
from frappe.core.doctype.user.user import STANDARD_USERS, throttle_user_creation
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import EMAIL_MATCH_PATTERN, get_url

from campit.cmp_camp.consent import allow_texts, get_text_terms
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import get_led_groups
from campit.cmp_camp.household import OTHER_ADULT, get_person, members
from campit.public_pages import (
	APP,
	CALLS_FROM_ONE_PLACE,
	HOUR,
	SIGN_IN,
	can_send_email,
	get_contact,
	limit_calls_for,
)
from campit.roles import APP_ROLES, DESK_ROLES, grant_camp_access
from campit.setup.demo import is_demo_site

DAY = 24 * HOUR
NAME_LENGTH = 80
# What a name may have besides letters and their marks: curly apostrophes, the Catalan dot, and the two signs that
# join letters in Persian and Indic scripts.
NAME_SIGNS = " .,-'\u2018\u2019\u00b7\u200c\u200d"

# What a user sees when they open the web app: the app itself, the screen "Is this your family?", the screen About
# you, or "The office will link your account".
READY, INVITED, ABOUT_YOU, OFFICE = "ready", "invited", "about_you", "office"


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=CALLS_FROM_ONE_PLACE, seconds=HOUR)
def create_account(email: str, full_name: str) -> None:
	"""Send *email* a link to its new account, or word that it has one.

	The answer is the same for both, and the work is done later, so that neither the words nor the time tell a
	guest who has an account.
	"""
	if not frappe.get_cached_doc("Cmp Settings").allow_family_accounts:
		frappe.throw(_("The camp adds the families itself. Please call the camp."))
	if is_demo_site():
		frappe.throw(_("This is a demo site. Try it with one of the sample logins."))
	if not can_send_email():
		frappe.throw(_("This site cannot send emails yet. Please call the camp, and they will help you."))

	email, full_name = get_tidy_email(email), get_tidy_name(full_name)
	limit_calls_for(email, "create_account")
	check_new_users()
	frappe.enqueue(open_account, queue="short", enqueue_after_commit=True, email=email, full_name=full_name)


def open_account(email: str, full_name: str) -> None:
	"""Make the account of *email*, which has no password before its holder chooses one from Frappe's email."""
	if user := frappe.db.get_value("User", {"email": email}):
		remind_holder(user)
		return

	first_name, _space, last_name = full_name.rpartition(" ")
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": first_name or last_name,
			"last_name": last_name if first_name else None,
			# Frappe opens it after the first password.
			"redirect_url": APP,
		}
	).insert(ignore_permissions=True)
	grant_camp_access(user.name, "Camp Family")


def remind_holder(name: str) -> None:
	"""Tell the holder of an account, at most once a day, that someone asked for a second one."""
	reminded = frappe.cache.make_key(f"campit_reminded:{name}")
	if name in STANDARD_USERS or not frappe.cache.set(reminded, 1, nx=True, ex=DAY):
		return

	user = frappe.get_doc("User", name)
	frappe.sendmail(
		recipients=user.email,
		subject=_("You already have an account"),
		template="camp_has_account",
		args={
			"first_name": user.first_name,
			"is_enabled": user.enabled,
			"sign_in": get_url(SIGN_IN, allow_header_override=False),
		},
		with_container=True,
		wrapper="templates/emails/auth_email.html",
	)


def check_new_users() -> None:
	"""Refuse here when Frappe takes no more new users in this hour. The queued job could tell nobody."""
	try:
		throttle_user_creation()
	except frappe.ValidationError:
		frappe.clear_last_message()
		frappe.throw(_("Many families are making an account right now. Please try again in an hour."))


def get_tidy_email(email: str) -> str:
	"""*email* in lower case, or a refusal when it is not one plain address."""
	email = email.strip().lower()
	if not is_email_address(email):
		frappe.throw(_("Enter an email address, such as anna@example.com."), frappe.InvalidEmailAddressError)
	return email


def is_email_address(text: str) -> bool:
	"""True when *text* is one plain address and nothing else."""
	return text.isascii() and bool(EMAIL_MATCH_PATTERN.fullmatch(text))


def get_tidy_name(name: str) -> str:
	"""*name* with single spaces, or a refusal.

	An email greets with it, and a guest or a family can send that email to a stranger. So a name has no digit and
	no sign of an address or of HTML, and a period always ends a word: "evil.example" would become a link.
	"""
	name = " ".join(name.replace(".", ". ").split())
	if not any(sign.isalpha() for sign in name):
		frappe.throw(_("Enter a name."), frappe.InvalidNameError)
	if len(name) > NAME_LENGTH:
		frappe.throw(_("Write the name shorter."), frappe.InvalidNameError)
	if not all(sign in NAME_SIGNS or unicodedata.category(sign)[0] in "LM" for sign in name):
		frappe.throw(_("Use only letters in the name."), frappe.InvalidNameError)
	return name


def link_or_ask() -> dict:
	"""Link a user who opens the web app to their person at camp, and tell what the app shows them first.

	The address of an account is proven: its password came by email, or the office made it. The unique `user` keeps
	two loads at once from making two people. It can link in a read, so the page commits.

	But anyone can add an adult with this address to their own household (campit/family.py). So the user is asked
	before they become such a person: a guardian there would see and change each child that they add.
	"""
	user = frappe.session.user
	if user in STANDARD_USERS or get_person(user):
		return {"state": READY}

	people = get_people_with_address(user)
	invitations = [person for person in people if is_invitation(person, user)]
	if invitations and len(invitations) == len(people):
		return {"state": INVITED, **get_invitation(invitations[0])}

	people = [person for person in people if person not in invitations]
	# The office named a group leader itself, often without a birth date.
	if len(people) == 1 and (people[0].life_stage == ADULT or get_led_groups(people[0].name)):
		link(user, people[0].name)
		frappe.local.flags.commit = True
		return {"state": READY}

	roles = {*DESK_ROLES, *APP_ROLES} & set(frappe.get_roles())
	if roles and "Camp User" not in roles:
		return {"state": READY}
	if people or not frappe.get_cached_doc("Cmp Settings").allow_family_accounts:
		return {"state": OFFICE, **get_contact()}
	first_name, last_name = frappe.db.get_value("User", user, ("first_name", "last_name"))
	return {
		"state": ABOUT_YOU,
		"first_name": first_name,
		"last_name": last_name,
		"text_terms": get_text_terms(),
	}


def link(user: str, person: str) -> None:
	"""Make *user* the login of *person*."""
	doc = frappe.get_doc("Cmp Person", person)
	doc.user = user
	doc.save(ignore_permissions=True)
	let_in(user)


def is_invitation(person: frappe._dict, user: str) -> bool:
	"""True when another family put *user*'s address on *person* in their household, and not the office."""
	is_from_family = person.owner != user and not frappe.has_permission(
		"Cmp Person", "create", user=person.owner
	)
	return is_from_family and bool(person.family)


def get_invitation(person: frappe._dict) -> dict:
	"""Whose household *person* was added to, for whoever has their address."""
	adults = [name for name in members(person.family, [ADULT, OTHER_ADULT]) if name != person.name]
	return {
		"person": person.name,
		"family_name": frappe.db.get_value("Cmp Household", person.family, "family_name"),
		"adults": [frappe.db.get_value("Cmp Person", name, "full_name") for name in adults],
	}


@frappe.whitelist(methods=["POST"])
def answer_invitation(person: str, is_my_family: bool) -> None:
	"""Become the *person* whom someone added with the user's address, or take the address off them. The app then
	loads again."""
	user = frappe.session.user
	invitations = [row.name for row in get_people_with_address(user) if is_invitation(row, user)]
	if get_person(user) or person not in invitations:
		# A second tap, or the office was faster.
		return
	if is_my_family:
		link(user, person)
	else:
		doc = frappe.get_doc("Cmp Person", person)
		doc.primary_email = None
		doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def save_about_you(first_name: str, last_name: str, primary_phone: str, text_me: bool = False) -> None:
	"""Make the person and the household of a user whom the camp does not know. The app then loads again.

	With *text_me* the camp may send texts to *primary_phone*.
	"""
	first_name, last_name, primary_phone = first_name.strip(), last_name.strip(), primary_phone.strip()
	if not first_name:
		frappe.throw(_("Enter your first name."))
	if not primary_phone:
		frappe.throw(_("Enter your mobile phone number."))
	if link_or_ask()["state"] != ABOUT_YOU:
		# A second tap, or the office was faster.
		return

	user = frappe.session.user
	person = frappe.get_doc(
		{
			"doctype": "Cmp Person",
			"first_name": first_name,
			"last_name": last_name,
			"primary_email": user,
			"primary_phone": primary_phone,
			"user": user,
		}
	).insert(ignore_permissions=True)
	open_household(person)
	if text_me:
		allow_texts(person.name)
	let_in(user)


def open_household(person: Document) -> Document:
	"""Make a household for *person*, its one adult and guardian."""
	return frappe.get_doc(
		{
			"doctype": "Cmp Household",
			"family_name": person.last_name or person.first_name,
			"primary_contact": person.name,
			"members": [{"member": person.name, "household_role": ADULT, "is_guardian": 1}],
		}
	).insert(ignore_permissions=True)


def get_people_with_address(email: str) -> list[frappe._dict]:
	"""The people with the address *email* and no login, without those known to be children.

	The database finds look-alikes too: a letter with an accent equals the plain one.
	"""
	people = frappe.get_all(
		"Cmp Person",
		filters={"primary_email": email, "user": ("is", "not set")},
		fields=["name", "primary_email", "life_stage", "family", "owner"],
		order_by="creation",
	)
	return [
		person
		for person in people
		if person.primary_email.strip().lower() == email.lower() and person.life_stage != CHILD
	]


def let_in(user: str) -> None:
	"""Give *user* the role of a family, unless they have it."""
	if "Camp User" not in frappe.get_roles(user):
		grant_camp_access(user, "Camp Family")
