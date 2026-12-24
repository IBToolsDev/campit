# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document

# Frappe's list of linked records would count it for everyone who can open a person in it.
exclude_from_linked_with = True


class CmpIncident(Document):
	"""An injury, an illness, a danger or bad behavior at camp, as someone on duty reported it."""
