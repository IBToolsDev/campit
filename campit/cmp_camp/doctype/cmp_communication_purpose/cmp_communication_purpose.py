# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

CAMP_UPDATES = "Camp Updates"
CAMP_SAFETY = "Camp Safety"
CAMP_PROMOTIONS = "Camp Promotions"

# Campit itself sends with these.
STARTER_PURPOSES = {
	CAMP_UPDATES: "News about your camp weeks, such as what to bring and changes of plan.",
	CAMP_SAFETY: "Urgent messages about the safety of the people at camp.",
	CAMP_PROMOTIONS: "New camp weeks and other offers from the camp.",
}


class CmpCommunicationPurpose(Document):
	def on_trash(self):
		if self.name in STARTER_PURPOSES:
			frappe.throw(_("Campit sends messages for {0}, so it stays.").format(frappe.bold(self.name)))


def insert_starter_purposes() -> None:
	"""Give a site the purposes that Campit sends with. The camp may change their descriptions."""
	for purpose, description in STARTER_PURPOSES.items():
		values = {"doctype": "Cmp Communication Purpose", "purpose": purpose, "description": description}
		frappe.get_doc(values).insert(ignore_permissions=True, ignore_if_duplicate=True)
