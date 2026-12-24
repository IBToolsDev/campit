# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, get_link_to_form, validate_url

from campit.cmp_camp.derived import refresh_people
from campit.cmp_camp.seats import lock_orders
from campit.cmp_money.account import allocate_all, confirm_held_places, get_open_accounts
from campit.cmp_money.amounts import format_money
from campit.payment_mode import FREE, can_pay_online, is_paid
from campit.setup.sample_data import is_sample

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# The years in which someone may become an adult.
ADULT_AGES = range(10, 31)
# So many accounts that are still open a message names.
MOST_NAMED = 20


class CmpSettings(Document):
	def save(self, *args, **kwargs) -> Document:
		# Before everything else, because an order must not come between a look at the accounts and the switch.
		lock_orders()
		return super().save(*args, **kwargs)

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
		if self.payment_mode == FREE and self.has_value_changed("payment_mode"):
			self.refuse_open_accounts()

	def on_update(self):
		if self.has_value_changed("adult_age") or self.has_value_changed("school_year_start_month"):
			frappe.enqueue(refresh_people, enqueue_after_commit=True)

	def on_change(self):
		"""Bring the money in step with the payment mode, which reads as the new one from here on."""
		before = self.get_doc_before_save()
		if before and before.payment_mode == FREE and is_paid():
			allocate_all()
		if is_paid() and not can_pay_online():
			confirm_held_places()

	def refuse_open_accounts(self):
		"""Free hides all money, so nobody may still owe some or get some back. The sample families may."""
		accounts = [
			account
			for account in get_open_accounts(for_update=True)
			if not is_sample(account.doctype, account.name)
		]
		if not accounts:
			return
		sentences = [describe_open_account(account) for account in accounts[:MOST_NAMED]]
		if len(accounts) > MOST_NAMED:
			sentences.append(_("And {0} more.").format(len(accounts) - MOST_NAMED))
		frappe.throw(sentences, title=_("Settle these accounts before camp is free"), as_list=True)


def describe_open_account(account: frappe._dict) -> str:
	"""Such as "Hale: $150.00 still to pay", with a link to the household or the organization."""
	link = get_link_to_form(account.doctype, account.name, escape_html(account.title))
	if account.balance:
		return _("{0}: {1} still to pay").format(link, format_money(account.balance))
	if account.credit:
		return _("{0}: {1} paid too much").format(link, format_money(account.credit))
	return _("{0}: a card payment has not come in yet").format(link)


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
