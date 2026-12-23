# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Family accounts: how a guest gets one, and which person a user of the web app is."""

import unicodedata

import frappe
from frappe import _
from frappe.core.doctype.user.user import STANDARD_USERS, throttle_user_creation
from frappe.rate_limiter import rate_limit
from frappe.utils import EMAIL_MATCH_PATTERN, get_url

from campit.public_pages import APP, CALLS_FROM_ONE_PLACE, HOUR, SIGN_IN, can_send_email, limit_calls_for
from campit.roles import grant_camp_access
from campit.setup.demo import is_demo_site

DAY = 24 * HOUR
NAME_LENGTH = 80
# What a name may have besides letters and their marks: curly apostrophes, the Catalan dot, and the two signs that
# join letters in Persian and Indic scripts.
NAME_SIGNS = " .,-'\u2018\u2019\u00b7\u200c\u200d"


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
