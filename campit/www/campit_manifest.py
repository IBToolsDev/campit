# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/campit_manifest.json: what a phone reads when a user puts the web app on its home screen.

The scope has no slash at the end, because /camp itself is not inside /camp/. In the JSON file a value goes
through tojson without the quotes around it, so that the file is valid JSON as it is.
"""

import frappe

from campit.web_app import get_camp

no_cache = 1


def get_context(context):
	# A browser asks for this without cookies: see campit_sw.py.
	frappe.local.response_headers.set("Cache-Control", "public,max-age=0,must-revalidate")
	context.camp = get_camp()
