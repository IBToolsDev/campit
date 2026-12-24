# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/unsubscribe: stop the emails about one purpose. Opening the page changes nothing (campit/unsubscribe.py)."""

import frappe
from frappe import _

from campit.public_pages import open_page
from campit.unsubscribe import get_allowed, read_link

no_cache = 1
sitemap = 0


def get_context(context):
	context.link = link = read_link(frappe.safe_decode(frappe.request.query_string))
	if not link:
		open_page(context, _("Not found"))
		context.http_status_code = 404
		return

	open_page(context, _("Stop these emails"))
	context.query = frappe.safe_decode(frappe.request.query_string)
	context.is_stopped = not get_allowed(link)
