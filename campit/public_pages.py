# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pages under /camp that need no sign-in: what each one shows, how a guest gets into the web app, and how
often a guest may call. hooks.website_route_rules has their addresses, templates/camp/base.html their look.
"""

import re
from posixpath import normpath
from urllib.parse import quote, unquote, urlsplit

import frappe
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.rate_limiter import rate_limit
from werkzeug.urls import iri_to_uri

from campit.web_app import get_camp

APP = "/camp"
SIGN_IN = "/camp/sign-in"

HOUR = 60 * 60
# Calls of one guest method in an hour. Many families can share one address on the Wi-Fi of a church.
CALLS_FROM_ONE_PLACE = 30
CALLS_FOR_ONE_EMAIL = 3


def open_page(context: frappe._dict, title: str) -> None:
	"""Give a page what the base template shows. Each page calls this in its get_context."""
	context.camp = get_camp()
	context.page_title = title


def get_sign_in_address(path: str) -> str:
	"""The sign-in page, which leads to *path* afterwards."""
	return f"{SIGN_IN}?redirect-to={quote(path)}"


def get_camp_path(path: str | None) -> str:
	"""*path* if it is an address inside the web app, else /camp: a link must not lead a user to another site."""
	# With /camp first, no browser reads the rest as the name of a server.
	if not re.match(r"/camp(?![^/?#])", path or "") or re.search(r"[\\\x00-\x1f\x7f]", path):
		return APP

	# A browser takes "..", also as %2e%2e, out of the address before it opens it.
	page = normpath(unquote(urlsplit(path).path))
	if page == SIGN_IN or not (page == APP or page.startswith(f"{APP}/")):
		return APP
	return iri_to_uri(path)


def limit_calls_for(email: str, method: str) -> None:
	"""Refuse a guest's call of *method* after too many for *email*, from whatever place they come.

	Frappe's limit counts the value in the request. So the tidy address goes back there, or each capital letter
	would start a new count.
	"""
	frappe.form_dict.email = email
	limit = rate_limit(
		key="email", limit=CALLS_FOR_ONE_EMAIL, seconds=HOUR, ip_based=False, endpoint=f"campit.{method}"
	)
	limit(lambda: None)()


def can_send_email() -> bool:
	return bool(EmailAccount.find_outgoing())


def get_contact() -> dict[str, str | None]:
	"""How a family reaches the camp: what Cmp Settings says, else what the site's Contact Us page says."""
	site = frappe.get_cached_doc("Contact Us Settings")
	settings = frappe.get_cached_doc("Cmp Settings")
	account = settings.email_account
	email = frappe.get_cached_value("Email Account", account, "email_id") if account else site.email_id
	return {"email": email, "phone": settings.phone or site.phone}
