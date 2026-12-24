# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What an address under /camp shows to everyone while it has no page yet."""

from frappe import _

from campit.public_pages import open_page

no_cache = 1
sitemap = 0


def get_context(context):
	open_page(context, _("Not found"))
	context.http_status_code = 404
