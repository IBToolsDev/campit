# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.model.document import Document

STARTER_LIST = (
	"Husband",
	"Wife",
	"Father",
	"Mother",
	"Son",
	"Daughter",
	"Brother",
	"Sister",
	"Grandfather",
	"Grandmother",
	"Grandson",
	"Granddaughter",
	"Uncle",
	"Aunt",
	"Nephew",
	"Niece",
	"Cousin",
	"Stepfather",
	"Stepmother",
	"Stepson",
	"Stepdaughter",
	"Stepbrother",
	"Stepsister",
	"Foster Parent",
	"Foster Child",
	"Legal Guardian",
	"Family Friend",
	"Neighbor",
)


class CmpRelationType(Document):
	pass


def insert_starter_list() -> None:
	"""Give a new site words to start with. The camp owns them from then on."""
	for word in STARTER_LIST:
		frappe.get_doc({"doctype": "Cmp Relation Type", "type": word}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
