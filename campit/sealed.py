# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The doctypes that hold children's health and safety data, and who may hold a permission row on each.

A sealed doctype grants no share, export, import, email or delete right and has no System Manager row. It
keeps Track Views on and Track Changes off (a Version row copies the data to every System Manager), has no
global search field, no web view, no Web Form and no place on a dashboard.
campit/tests/test_sealed_hygiene.py checks each of these for each sealed doctype that exists.
"""

SEALED_DOCTYPES: dict[str, tuple[str, ...]] = {
	"Cmp Health Profile": ("Camp Health",),
	"Cmp Medication": ("Camp Health",),
	"Cmp Medication Dose": ("Camp Health",),
	"Cmp Health Visit": ("Camp Health",),
	"Cmp Incident": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Incident Person": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Pickup Restriction": ("Camp Manager",),
	"Cmp Background Check": ("Camp Manager",),
}
# The Health Sheet and the MAR Sheet print from these two. No other sealed doctype prints.
PRINTABLE_DOCTYPES = ("Cmp Health Profile", "Cmp Medication")
