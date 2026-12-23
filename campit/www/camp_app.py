# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The page that holds the web app (frontend/), for /camp and every path under it.

frontend/ builds camp_app.html. Each user's page holds their own CSRF token, so it never enters Frappe's
page cache, which is keyed by path alone.
"""

import frappe

from campit.public_pages import get_sign_in_address
from campit.web_app import get_boot, get_camp

no_cache = 1
sitemap = 0


def get_context(context):
	if frappe.session.user == "Guest":
		path = frappe.request.full_path.rstrip("?")
		frappe.local.flags.redirect_location = get_sign_in_address(path)
		raise frappe.Redirect(302)

	context.camp = get_camp()
	context.boot = get_boot()
