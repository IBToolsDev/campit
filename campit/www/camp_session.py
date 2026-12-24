# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/sessions/<name>: one camp week, with the way to register."""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import get_url

from campit.inquiries import get_form
from campit.public_pages import open_page
from campit.public_sessions import get_page

no_cache = 1
sitemap = 0


def get_context(context):
	context.session = page = get_page(frappe.form_dict.name)
	if not page:
		open_page(context, _("Not found"))
		context.http_status_code = 404
		return

	open_page(context, page["title"])
	if get_form():
		context.inquire = f"/camp/inquire?session={quote(frappe.form_dict.name)}"
	context.share = {
		"title": page["title"],
		"description": " · ".join(
			part for part in (page["dates"], page["who"], page["description"][:150]) if part
		),
		"image": get_url(page["picture"] or context.camp["logo"]),
		"url": get_url(page["address"]),
	}
