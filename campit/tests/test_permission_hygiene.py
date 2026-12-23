# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Permission rules that fail with no error: hook pairs, change tracking and public attachments."""

from frappe.tests import UnitTestCase

from campit import hooks
from campit.tests.shipped import get_doctypes

# People, registrations and money: who changed what must stay on record.
TRACKED_DOCTYPES = (
	"Cmp Person",
	"Cmp Household",
	"Cmp Authorized Pickup",
	"Cmp Registration",
	"Cmp Payment",
)
# The logo, which guests see.
PUBLIC_ATTACHMENTS = ("Cmp Settings",)


def get_one_sided_hooks(has_permission: dict, query_conditions: dict) -> list[str]:
	"""Doctypes with one permission hook and not the other: opening and listing then disagree."""
	return sorted(set(has_permission) ^ set(query_conditions))


def get_problems(name: str, data: dict) -> list[str]:
	problems = []
	if name in TRACKED_DOCTYPES and not data.get("track_changes"):
		problems.append("turn Track Changes on")
	if name not in PUBLIC_ATTACHMENTS and data.get("make_attachments_public"):
		problems.append("keep attachments private")
	return problems


class TestPermissions(UnitTestCase):
	def test_the_two_permission_hooks_come_in_pairs(self):
		one_sided = get_one_sided_hooks(
			getattr(hooks, "has_permission", {}), getattr(hooks, "permission_query_conditions", {})
		)
		self.assertEqual(one_sided, [])
		self.assertEqual(
			get_one_sided_hooks({"Cmp Person": "a"}, {"Cmp Cabin": "b"}), ["Cmp Cabin", "Cmp Person"]
		)

	def test_changes_are_tracked_and_attachments_private(self):
		found = {
			name: problems for name, data in get_doctypes().items() if (problems := get_problems(name, data))
		}
		self.assertEqual(found, {})

	def test_a_breach_is_found(self):
		self.assertEqual(get_problems("Cmp Person", {}), ["turn Track Changes on"])
		self.assertEqual(
			get_problems("Cmp Cabin", {"make_attachments_public": 1}), ["keep attachments private"]
		)
		self.assertEqual(get_problems("Cmp Settings", {"make_attachments_public": 1}), [])
