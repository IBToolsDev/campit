# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/inquire: a church or another group asks the camp for places."""

import frappe
from frappe import _

from campit.cmp_camp.questions import get_choices
from campit.inquiries import get_form
from campit.public_pages import open_page
from campit.public_sessions import get_dates, get_public_sessions

no_cache = 1
sitemap = 0


def get_context(context):
	context.form = get_form()
	if not context.form:
		open_page(context, _("Not found"))
		context.http_status_code = 404
		return

	open_page(context, _("Bring a group"))
	context.get_choices = get_choices
	context.weeks = [
		{
			"name": week.name,
			"label": f"{week.title}, {get_dates(week.start_date, week.end_date)}",
			"is_chosen": week.name == frappe.form_dict.session,
		}
		for week in get_public_sessions()
	]
	# Frappe asks a signed-in user for it, and a guest has none.
	is_guest = frappe.session.user == "Guest"
	context.csrf_token = None if is_guest else frappe.sessions.get_csrf_token()
