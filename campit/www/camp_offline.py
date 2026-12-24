# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp_offline: what the web app shows instead of a page that did not come. Its service worker keeps a copy, so
the page is the same for every user and stands on its own: no file, no script of its own and no personal data."""

from campit.web_app import get_camp

no_cache = 1
sitemap = 0


def get_context(context):
	context.camp = get_camp()
