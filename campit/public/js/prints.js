// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * The buttons that print a camp week, a health form and the medicines of a camper. Frappe's own Print menu needs the right
 * to print the doctype, which nobody has on a health record, because it would print whole lists too. The server asks for
 * the role again when it makes the paper.
 */

frappe.provide("campit");

const MANAGER = "Camp Manager";
const NURSE = "Camp Health";
const PRINTS = {
	"Cmp Session": [
		{ format: "Camp Session Packet", label: __("Session Packet"), roles: [MANAGER] },
		{ format: "Camp Cabin Roster", label: __("Cabin Roster"), roles: [MANAGER, NURSE] },
		{ format: "Camp Daily Schedule", label: __("Daily Schedule"), roles: [MANAGER, NURSE] },
		{ format: "Camp Pickup Sheet", label: __("Pickup Sheet"), roles: [MANAGER] },
		{ format: "Camp Kitchen Sheet", label: __("Kitchen Sheet"), roles: [MANAGER, NURSE] },
		{ format: "Camp Health Sheet", label: __("Health Sheets"), roles: [NURSE] },
		{ format: "Camp MAR Sheet", label: __("MAR Sheets"), roles: [NURSE] },
	],
	"Cmp Health Profile": [
		{ format: "Camp Health Sheet", label: __("Print Health Sheet"), roles: [NURSE] },
	],
	"Cmp Medication": [{ format: "Camp MAR Sheet", label: __("Print MAR Sheet"), roles: [NURSE] }],
};
// A camp without a health center records no doses.
const SWITCHED = ["Camp MAR Sheet"];

campit.add_print_buttons = (frm) => {
	if (frm.is_new()) return;
	const { doctype, docname } = frm;
	const prints = PRINTS[doctype].filter(
		({ format, roles }) =>
			roles.some((role) => frappe.user_roles.includes(role)) &&
			(frappe.boot.campit_health_center || !SWITCHED.includes(format))
	);
	// One alone needs no menu.
	const group = PRINTS[doctype].length > 1 ? __("Print") : null;
	for (const { format, label } of prints) {
		frm.add_custom_button(
			label,
			() => {
				if (frm.is_dirty()) frappe.msgprint(__("Save your changes first."));
				else frappe.utils.print(doctype, docname, format);
			},
			group
		);
	}
};
