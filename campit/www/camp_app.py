# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The page that holds the web app (frontend/), for /camp and every path under it.

frontend/ builds camp_app.html. Each user's page holds their own CSRF token, so it never enters Frappe's
page cache, which is keyed by path alone.
"""

from typing import NoReturn

import frappe

from campit.accounts import link_or_ask
from campit.public_pages import get_sign_in_address
from campit.web_app import get_boot, get_camp

no_cache = 1
sitemap = 0


def get_context(context):
	if frappe.session.user == "Guest":
		go_to(get_sign_in_address(get_path()))

	# First, because it can give the user a role.
	try:
		account = link_or_ask()
	except (frappe.QueryDeadlockError, frappe.TimestampMismatchError):
		# The same user opened the app twice, and the other load was faster. The next one finds what that did.
		go_to(get_path())

	context.camp = get_camp()
	context.boot = get_boot()
	context.boot["campit"]["account"] = account


def get_path() -> str:
	return frappe.request.full_path.rstrip("?")


def go_to(address: str) -> NoReturn:
	frappe.local.flags.redirect_location = address
	raise frappe.Redirect(302)
