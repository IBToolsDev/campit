# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/sessions: the camp weeks that are open to families."""

import frappe
from frappe import _
from frappe.utils import get_url

from campit.inquiries import get_form
from campit.public_pages import open_page
from campit.public_sessions import LIST, get_list

no_cache = 1
sitemap = 0


def get_context(context):
	open_page(context, _("Camp weeks"))
	context.groups = get_list()
	context.takes_inquiries = bool(get_form())
	context.give_url = frappe.get_cached_doc("Cmp Settings").give_url
	context.share = {
		"title": _("Camp weeks at {0}").format(context.camp["name"]),
		"description": _("See the dates and sign up for camp."),
		"image": get_url(context.camp["logo"]),
		"url": get_url(LIST),
	}
