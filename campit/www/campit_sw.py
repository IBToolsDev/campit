# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/campit_sw.js: the service worker of the web app, at the root of the site so that its scope can be /camp."""

from hashlib import sha256
from pathlib import Path

import frappe

from campit.web_app import get_camp

no_cache = 1


def get_context(context):
	# WebKit asks for a newer worker without the user's cookies. Frappe puts no cookies on a public answer, so a
	# guest's cookies cannot take the place of the user's and sign them out.
	frappe.local.response_headers.set("Cache-Control", "public,max-age=0,must-revalidate")

	context.kept = " ".join(["/camp_offline", *get_app_files()])
	# The page before its translation: without cookies this is not in the language of the user.
	offline_page = Path(frappe.get_app_path("campit", "www", "camp_offline.html")).read_text()
	content = f"{context.kept}{offline_page}{get_camp()}"
	context.cache = "campit-" + sha256(content.encode()).hexdigest()[:12]


def get_app_files() -> list[str]:
	"""The addresses of the scripts and styles of this build. The browser keeps the fonts by itself."""
	folder = Path(frappe.get_app_path("campit", "public", "frontend", "assets"))
	names = sorted(file.name for file in folder.glob("*") if file.suffix in (".js", ".css"))
	return [f"/assets/campit/frontend/assets/{name}" for name in names]
