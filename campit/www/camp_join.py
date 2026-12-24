# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/join/<code>: the camp week of a group, with the way to register as one of its campers."""

import frappe
from frappe import _

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import find_open_group
from campit.public_pages import open_page
from campit.public_sessions import get_page

no_cache = 1
sitemap = 0


def get_context(context):
	context.group = group = find_open_group(frappe.form_dict.code or "")
	context.session = page = get_page(group.event, group) if group else None
	if page:
		open_page(context, page["title"])
		return

	open_page(context, _("Not found"))
	context.reason = _("The group is closed, or its link has a mistake in it. Please ask your group leader.")
	context.http_status_code = 404
