// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const METHODS = "campit.cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type";

frappe.ui.form.on("Cmp Background Check Type", {
	// A position counts only when it is named like the staff selection of a camp week, so offer those names.
	async refresh(frm) {
		const { message: names } = await frappe.call({
			method: `${METHODS}.get_positions`,
			type: "GET",
		});
		const $field = frm.fields_dict.positions.$wrapper;
		$field.find(".campit-positions").remove();
		if (!names.length) return;

		const $names = $(`<div class="campit-positions mb-3"></div>`).appendTo($field);
		for (const name of names) {
			$("<button type='button' class='btn btn-xs btn-default mr-2 mb-2'>")
				.text(name)
				.on("click", () => add_position(frm, name))
				.appendTo($names);
		}
	},
});

function add_position(frm, name) {
	const lines = (frm.doc.positions || "").split("\n").filter((line) => line.trim());
	if (!lines.includes(name)) frm.set_value("positions", [...lines, name].join("\n"));
}
