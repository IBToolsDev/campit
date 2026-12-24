# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What people type into a text field of CampIT is text on every page, and never HTML.

Frappe's print view puts such a field into the page as it is. So each save puts a space after a "<" that could begin
a tag. All else stays as it was typed, such as "Tom & Ann", "5 < 6" and "I <3 camp", and a page that escapes the text
escapes it once.
"""

import re

from frappe.model.document import Document

# What a browser takes for the beginning of a tag or a comment.
TAG_START = re.compile(r"<(?=[a-zA-Z/!?])")
# Not Text Editor: the office formats its messages.
TEXT_FIELDS = ("Data", "Small Text", "Text", "Long Text", "Autocomplete")


def keep_plain(doc: Document, method: str | None = None) -> None:
	"""validate of every doctype, so that a new one of CampIT is covered too."""
	if not doc.doctype.startswith("Cmp "):
		return
	for row in (doc, *doc.get_all_children()):
		for field in row.meta.fields:
			text = row.get(field.fieldname) if field.fieldtype in TEXT_FIELDS else None
			if isinstance(text, str) and "<" in text:
				row.set(field.fieldname, TAG_START.sub("< ", text))
