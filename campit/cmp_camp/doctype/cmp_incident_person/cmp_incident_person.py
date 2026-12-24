# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from frappe.model.document import Document


class CmpIncidentPerson(Document):
	"""Someone in an incident: a person of Campit, or a name that the reporter typed."""
