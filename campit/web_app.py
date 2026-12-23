# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the web app at /camp (frontend/) shows before it asks the server for anything."""

import frappe
from frappe.translate import get_translations_from_apps, get_user_translations
from frappe.utils import get_fullname


def get_camp() -> dict:
	"""The camp's name, logo and color. The one place to change when a camp can set its own."""
	return {"name": "CampIT", "logo": "/assets/campit/images/campit-logo.svg", "color": "#168A48"}


def get_boot() -> dict:
	"""The page's boot, all plain JSON: window.csrf_token and window.campit (frontend/src/boot.ts)."""
	camp = get_camp()
	return {
		"csrf_token": frappe.sessions.get_csrf_token(),
		"campit": {
			"camp": {"name": camp["name"], "logo": camp["logo"]},
			"user": get_user(),
			"translations": get_app_translations(frappe.local.lang),
		},
	}


def get_user() -> dict:
	"""The signed-in user: names, photo, and whether the office pages are open to them."""
	user = frappe.session.user
	values = frappe.get_cached_value("User", user, ("first_name", "user_image", "user_type"), as_dict=True)
	return {
		"first_name": values.first_name,
		"full_name": get_fullname(user),
		"image": values.user_image,
		"has_desk_access": values.user_type == "System User",
	}


def get_app_translations(language: str) -> dict[str, str]:
	"""CampIT's own texts in *language*, with the site's Translation records over them."""
	return {**get_translations_from_apps(language, ["campit"]), **get_user_translations(language)}
