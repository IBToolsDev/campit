# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpHealthVisit(Document):
	"""One visit to the health center."""
