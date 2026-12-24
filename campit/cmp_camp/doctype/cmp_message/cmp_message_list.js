// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// A free camp has nothing to pay, so neither the list nor the form offers an audience for that.
if (!frappe.boot.campit_paid) {
	const field = frappe.meta.get_docfield("Cmp Message", "send_to");
	const options = field.options.split("\n").filter((option) => option !== "Unpaid Balance");
	field.options = options.join("\n");
}
