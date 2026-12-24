# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/apply: what the camp says to people who want to serve, and the way to the application in the web app."""

from frappe import _
from frappe.utils import get_url

from campit.public_pages import get_contact, open_page
from campit.staff_applications import get_closed_text, get_forms

no_cache = 1
sitemap = 0


def get_context(context):
	open_page(context, _("Serve at camp"))
	forms = get_forms()
	if not forms:
		context.closed_text = get_closed_text()
		context.contact = get_contact()
		return

	context.form = form = forms[0]
	context.share = {
		"title": form.title,
		"description": (form.description or "")[:200],
		"image": get_url(context.camp["logo"]),
		"url": get_url("/camp/apply"),
	}
