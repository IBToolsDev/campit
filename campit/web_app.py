# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the web app at /camp (frontend/) shows before it asks the server for anything."""

import frappe
from frappe.translate import get_translations_from_apps, get_user_translations
from frappe.utils import get_fullname

from campit.payment_mode import get_payment_mode, is_paid
from campit.roles import APP_ROLES, DESK_ROLES

# The switches of Cmp Settings that show or hide a part of the web app.
SWITCHES = ("enable_health_center", "enable_staff_hiring", "enable_decisions", "security_codes")


def get_camp() -> dict:
	"""The camp's name, logo and color, or CampIT's own for what the camp has not set. Guests see these."""
	settings = frappe.get_cached_doc("Cmp Settings")
	return {
		"name": settings.camp_name or "CampIT",
		"logo": settings.logo or "/assets/campit/images/campit-logo.svg",
		"color": settings.brand_color or "#168A48",
	}


def get_boot() -> dict:
	"""The page's boot, all plain JSON: window.csrf_token and window.campit (frontend/src/boot.ts)."""
	camp = get_camp()
	settings = frappe.get_cached_doc("Cmp Settings")
	return {
		"csrf_token": frappe.sessions.get_csrf_token(),
		"campit": {
			"camp": {"name": camp["name"], "logo": camp["logo"]},
			"payment_mode": get_payment_mode(),
			**({"currency": frappe.db.get_default("currency")} if is_paid() else {}),
			"switches": {switch: bool(settings.get(switch)) for switch in SWITCHES},
			"user": get_user(),
			"roles": [role for role in (*DESK_ROLES, *APP_ROLES) if role in frappe.get_roles()],
			"translations": get_app_translations(frappe.local.lang),
		},
	}


def get_user() -> dict:
	"""The signed-in user: names, photo, and whether they have work to do in the office pages.

	Not every System User has: another app on the site can have its own staff, who are only parents here.
	"""
	user = frappe.session.user
	values = frappe.get_cached_value("User", user, ("first_name", "user_image"), as_dict=True)
	return {
		"first_name": values.first_name,
		"full_name": get_fullname(user),
		"image": values.user_image,
		"has_desk_access": bool({*DESK_ROLES, "System Manager"} & set(frappe.get_roles())),
	}


def get_app_translations(language: str) -> dict[str, str]:
	"""CampIT's own texts in *language*, with the site's Translation records over them."""
	return {**get_translations_from_apps(language, ["campit"]), **get_user_translations(language)}
