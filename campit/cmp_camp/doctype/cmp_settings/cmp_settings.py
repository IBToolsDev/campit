# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import comma_and, escape_html, get_link_to_form, validate_url

from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import get_missing_kinds
from campit.cmp_camp.readiness import refresh_everyone

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# The years in which someone may become an adult.
ADULT_AGES = range(10, 31)
# What decides who is a child, in which grade, and which forms are from this season.
AGE_FIELDS = ("adult_age", "school_year_start_month", "season_start_month")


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
		if any(self.has_value_changed(field) for field in AGE_FIELDS):
			frappe.enqueue(refresh_everyone, queue="long", enqueue_after_commit=True)
		if self.enable_staff_hiring and (kinds := get_missing_kinds()):
			self.name_missing_forms(kinds)

	def name_missing_forms(self, kinds: list[str]):
		"""Say what still keeps people from applying: of each of *kinds* the camp needs a form that is in use."""
		found = []
		for kind in kinds:
			forms = frappe.get_all(
				"Cmp Question Set", filters={"kind": kind}, fields=["name", "title"], order_by="creation"
			)
			links = [
				get_link_to_form("Cmp Question Set", form.name, escape_html(form.title)) for form in forms
			]
			found.append(" / ".join(links) or _("a new form of the kind {0}").format(_(kind)))
		frappe.msgprint(
			_(
				"Nobody can apply yet, because a form is not in use: {0}. Read the questions, change what does not fit, and tick Active."
			).format(comma_and(found, add_quotes=False)),
			title=_("Staff Applications"),
			indicator="orange",
		)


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
