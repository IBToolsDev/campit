# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the camp asks of its staff, and of whom. What it means for a person is in campit/cmp_staff/clearance.py."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

BACKGROUND_CHECK, CERTIFICATION, TRAINING = "Background Check", "Certification", "Training"
ALL_STAFF, SOME_POSITIONS, NOT_REQUIRED = "All Staff", "Some Positions", "Not Required"

# Neither the kinds nor the years are advice: each camp has its own insurer and state.
WHO_DECIDES = "Your camp's insurance company and the law of your state decide what you need, and for how long it counts. Ask them, and change this to fit."
STARTER_TYPES = (
	{
		"type": "Background Check",
		"kind": BACKGROUND_CHECK,
		"required_for": ALL_STAFF,
		"valid_for_years": 2,
		"adults_only": 1,
	},
	{
		"type": "Child Protection Training",
		"kind": TRAINING,
		"required_for": ALL_STAFF,
		"valid_for_years": 1,
	},
	{
		"type": "First Aid and CPR",
		"kind": CERTIFICATION,
		"required_for": SOME_POSITIONS,
		"positions": "Lifeguard",
		"valid_for_years": 2,
	},
	{
		"type": "Lifeguard Certification",
		"kind": CERTIFICATION,
		"required_for": SOME_POSITIONS,
		"positions": "Lifeguard",
		"valid_for_years": 2,
	},
)


class CmpBackgroundCheckType(Document):
	def validate(self):
		names = dict.fromkeys(" ".join(line.split()) for line in (self.positions or "").splitlines())
		self.positions = "\n".join(name for name in names if name)
		if self.required_for != SOME_POSITIONS:
			return
		if not self.positions:
			frappe.throw(_("Type at least one position, or choose All Staff or Not Required."))
		self.warn_about_unknown_positions()

	def warn_about_unknown_positions(self):
		known = {get_key(name) for name in get_position_names()}
		unknown = [name for name in self.positions.splitlines() if get_key(name) not in known]
		if unknown:
			frappe.msgprint(
				_(
					"No camp week has a staff selection with this name yet: {0}. Nobody needs this check until one has."
				).format(", ".join(frappe.bold(escape_html(name)) for name in unknown)),
				title=_("Look at the Positions"),
				indicator="orange",
			)


def is_required_for(check_type: frappe._dict, selection: str | None) -> bool:
	"""True when someone in the staff selection *selection* needs *check_type*, a row of this doctype."""
	if not check_type.is_active:
		return False
	if check_type.required_for == SOME_POSITIONS:
		return get_key(selection) in {get_key(name) for name in (check_type.positions or "").splitlines()}
	return check_type.required_for == ALL_STAFF


def get_key(position: str | None) -> str:
	"""*position* without regard to case and spaces."""
	return "".join((position or "").casefold().split())


@frappe.whitelist(methods=["GET"])
def get_positions() -> list[str]:
	"""The staff selections of all camp weeks, for the form to offer."""
	frappe.has_permission("Cmp Background Check Type", "read", throw=True)
	return get_position_names()


def get_position_names() -> list[str]:
	filters = {"parenttype": "Cmp Session", "is_staff": 1}
	names = frappe.get_all("Cmp Session Selection", filters=filters, pluck="selection", distinct=True)
	return sorted(names, key=str.casefold)


def insert_starter_types() -> None:
	"""Give a new site the usual checks of a camp. The camp owns them from then on."""
	for values in STARTER_TYPES:
		frappe.get_doc({"doctype": "Cmp Background Check Type", "description": WHO_DECIDES, **values}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
