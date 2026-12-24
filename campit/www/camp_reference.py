# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/reference/<key>: a referee answers the questions of the camp. Opening it changes nothing (campit/references.py)."""

import frappe
from frappe import _

from campit.cmp_camp.questions import get_choices
from campit.public_pages import get_contact, open_page
from campit.references import OPEN, open_reference

no_cache = 1
sitemap = 0


def get_context(context):
	# The address opens the page, so no search engine and no other site gets it.
	frappe.local.response_headers.set("X-Robots-Tag", "noindex, nofollow")
	frappe.local.response_headers.set("Referrer-Policy", "no-referrer")
	frappe.local.response_headers.set("Cache-Control", "no-store")
	open_page(context, _("Reference"))
	context.key = frappe.form_dict.key or ""
	context.contact = get_contact()
	context.get_choices = get_choices
	try:
		context.reference = reference = open_reference(context.key)
	except frappe.RateLimitExceededError:
		frappe.clear_last_message()
		context.http_status_code = 429
		return
	if reference.state == OPEN:
		context.form = frappe.get_cached_doc("Cmp Question Set", reference.form)
