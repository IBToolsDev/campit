# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Family accounts: how a guest gets one, and which person a user of the web app is."""

import unicodedata
from urllib.parse import quote

import frappe
from frappe import _
from frappe.core.doctype.user.user import STANDARD_USERS, throttle_user_creation
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.rate_limiter import rate_limit
from frappe.utils import EMAIL_MATCH_PATTERN, escape_html, get_fullname, get_url
from frappe.utils.user import get_users_with_role

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import get_person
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

# What a user sees when they open the web app: the app itself, the screen About you, or "The office will link your
# account".
READY, ABOUT_YOU, OFFICE = "ready", "about_you", "office"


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
	if name in STANDARD_USERS or not is_first_today("reminded", name):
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


def is_first_today(what: str, user: str) -> bool:
	"""True once a day for each *user* and *what*, such as a reminder, however often someone causes it."""
	return bool(frappe.cache.set(frappe.cache.make_key(f"campit_{what}:{user}"), 1, nx=True, ex=DAY))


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
	if not email.isascii() or not EMAIL_MATCH_PATTERN.fullmatch(email):
		frappe.throw(
			_("Enter your email address, such as anna@example.com."), frappe.InvalidEmailAddressError
		)
	return email


def get_tidy_name(name: str) -> str:
	"""*name* with single spaces, or a refusal.

	Frappe's email greets with it, and a guest can send that email to a stranger. So a name has no digit and no
	sign of an address or of HTML, and a period always ends a word: "evil.example" would become a link.
	"""
	name = " ".join(name.replace(".", ". ").split())
	if not any(sign.isalpha() for sign in name):
		frappe.throw(_("Enter your name."), frappe.InvalidNameError)
	if len(name) > NAME_LENGTH:
		frappe.throw(_("Write your name shorter."), frappe.InvalidNameError)
	if not all(sign in NAME_SIGNS or unicodedata.category(sign)[0] in "LM" for sign in name):
		frappe.throw(_("Use only letters in your name."), frappe.InvalidNameError)
	return name


def link_or_ask() -> dict:
	"""Link a user who opens the web app to their person at camp, and tell what the app shows them first.

	The address of an account is proven: its password came by email, or the office made it. The unique `user` keeps
	two loads at once from making two people. It can link in a read, so the page commits.
	"""
	user = frappe.session.user
	if user in STANDARD_USERS:
		return {"state": READY}

	roles = {*DESK_ROLES, *APP_ROLES} & set(frappe.get_roles())
	if get_person(user):
		if not roles:
			# The office chose the login of another app's user on the person's page.
			let_in(user)
			frappe.local.flags.commit = True
		return {"state": READY}

	people = get_people_with_address(user)
	# An office often writes the parent's address on the child's page too.
	others = [person for person in people if person.life_stage != CHILD]
	if len(others) == 1 and others[0].life_stage == ADULT:
		person = frappe.get_doc("Cmp Person", others[0].name)
		person.user = user
		person.save(ignore_permissions=True)
		let_in(user)
		frappe.local.flags.commit = True
		return {"state": READY}

	if roles and "Camp User" not in roles:
		return {"state": READY}
	if people or not frappe.get_cached_doc("Cmp Settings").allow_family_accounts:
		tell_office(user)
		return {"state": OFFICE, **get_contact()}
	first_name, last_name = frappe.db.get_value("User", user, ("first_name", "last_name"))
	return {"state": ABOUT_YOU, "first_name": first_name, "last_name": last_name}


def tell_office(user: str) -> None:
	"""Tell the camp managers, at most once a day, that *user* waits until they choose the login of a person."""
	if not is_first_today("waits", user):
		return

	title = _(
		"{0} ({1}) is waiting to use the camp app. Open the right person and choose this account in Login. If they are not in CampIT yet, add them first."
	).format(frappe.bold(escape_html(get_fullname(user))), escape_html(user))
	notification = {
		"type": "Alert",
		"title": title,
		"document_type": "Cmp Person",
		"link": f"/desk/cmp-person?primary_email={quote(user)}",
		"from_user": user,
	}
	enqueue_create_notification(get_users_with_role("Camp Manager"), notification)
	# The user only opened a page.
	frappe.local.flags.commit = True


@frappe.whitelist(methods=["POST"])
def save_about_you(first_name: str, last_name: str, primary_phone: str) -> None:
	"""Make the person and the household of a user whom the camp does not know. The app then loads again."""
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
	frappe.get_doc(
		{
			"doctype": "Cmp Household",
			"family_name": last_name or first_name,
			"primary_contact": person.name,
			"members": [{"member": person.name, "household_role": ADULT, "is_guardian": 1}],
		}
	).insert(ignore_permissions=True)
	let_in(user)


def get_people_with_address(email: str) -> list[frappe._dict]:
	"""The people with the address *email* and no login.

	The database finds look-alikes too: a letter with an accent equals the plain one.
	"""
	people = frappe.get_all(
		"Cmp Person",
		filters={"primary_email": email, "user": ("is", "not set")},
		fields=["name", "primary_email", "life_stage"],
	)
	return [person for person in people if person.primary_email.strip().lower() == email.lower()]


def let_in(user: str) -> None:
	"""Give *user* the role of a family, unless they have it."""
	if "Camp User" not in frappe.get_roles(user):
		grant_camp_access(user, "Camp Family")
