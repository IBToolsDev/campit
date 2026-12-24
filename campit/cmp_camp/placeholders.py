# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The placeholders of a message, such as {{ first_name }}: filled in for each person, and checked on save.

The office writes these texts, and Frappe's own Jinja would hand their author the whole database. So they run in
a sandbox that knows nothing but the values it is given.
"""

import frappe
from frappe import _
from jinja2 import StrictUndefined, TemplateError, meta
from jinja2.sandbox import SandboxedEnvironment

from campit.web_app import get_camp

PERSON_FIELDS = ("first_name", "last_name", "full_name")
PLACEHOLDERS = (*PERSON_FIELDS, "camp_name")

TEXT = SandboxedEnvironment(undefined=StrictUndefined)
HTML = SandboxedEnvironment(undefined=StrictUndefined, autoescape=True)


def render(source: str | None, values: dict, is_html: bool = False) -> str:
	"""*source* filled in with *values*. In HTML they are escaped, except Markup."""
	# nosemgrep: frappe-format-string-injection (a sandbox, which knows nothing but the values)
	return (HTML if is_html else TEXT).from_string(source or "").render(values)


def check_placeholders(source: str | None, label: str, extra: tuple[str, ...] = ()) -> None:
	"""Refuse *source*, the text of the field *label*, when it uses anything but the placeholders and *extra*."""
	known = (*PLACEHOLDERS, *extra)
	try:
		unknown = meta.find_undeclared_variables(TEXT.parse(source or "")) - set(known)
		if not unknown:
			# Some mistakes, such as an unknown filter, show only when it runs.
			render(source, dict.fromkeys(known, "x"))
	except (TemplateError, ArithmeticError, LookupError, TypeError, ValueError) as error:
		frappe.throw(_("{0} cannot be filled in for each person: {1}").format(label, error))
	if unknown:
		frappe.throw(
			_("{0} uses {1}, which CampIT does not know. Use only these: {2}.").format(
				label, get_list(sorted(unknown)), get_list(known)
			)
		)


def get_list(names: list[str] | tuple[str, ...]) -> str:
	return ", ".join(f"{{{{ {name} }}}}" for name in names)


def get_person_values(people: list[str]) -> dict[str, dict]:
	"""{person: the values of the placeholders} for *people*."""
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", people)}, fields=["name", *PERSON_FIELDS])
	return {row.pop("name"): get_values(row) for row in rows}


def get_values(names: dict) -> dict[str, str]:
	return {**{field: names.get(field) or "" for field in PERSON_FIELDS}, "camp_name": get_camp()["name"]}
