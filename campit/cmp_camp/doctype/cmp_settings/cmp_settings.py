# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_url

from campit.cmp_camp.derived import refresh_people

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# The years in which someone may become an adult.
ADULT_AGES = range(10, 31)


class CmpSettings(Document):
	def validate(self):
		# The web app puts it into its styles.
		if self.brand_color and not COLOR.fullmatch(self.brand_color):
			frappe.throw(
				_("Choose the color again. {0} is not a color.").format(frappe.bold(self.brand_color))
			)
		if self.logo and self.logo.startswith("/private/"):
			frappe.throw(
				_("The file of the logo is private, so families can't see it. Add it as a public file.")
			)
		if self.adult_age not in ADULT_AGES:
			frappe.throw(_("Adult Age must be from {0} to {1}.").format(ADULT_AGES[0], ADULT_AGES[-1]))
		if self.give_url:
			validate_url(self.give_url, throw=True, valid_schemes=("https", "http"))

	def on_update(self):
		if self.has_value_changed("adult_age") or self.has_value_changed("school_year_start_month"):
			frappe.enqueue(refresh_people, enqueue_after_commit=True)


def save_defaults() -> None:
	"""Save the settings once on a new site: a Single that was never saved has no values in the database."""
	if frappe.db.get_singles_dict("Cmp Settings"):
		return
	settings = frappe.get_single("Cmp Settings")
	if is_shared_site() and frappe.get_website_settings("disable_signup"):
		settings.allow_family_accounts = 0
	settings.save(ignore_permissions=True)


def is_shared_site() -> bool:
	"""True beside other apps, whose people decided about sign-up. On a new site Frappe's default says nothing."""
	return bool(set(frappe.get_installed_apps()) - {"frappe", "payments", "campit"})
