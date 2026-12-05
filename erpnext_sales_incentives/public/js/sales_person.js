frappe.ui.form.on("Sales Person", {
	refresh(frm) {
		sync_customer_type_options(frm);
	},
});

function sync_customer_type_options(frm) {
	frappe.call({
		method: "erpnext_sales_incentives.sales_incentives.sales_team.get_customer_type_select_options",
		callback(r) {
			const options = (r.message || []).join("\n");
			const grid = frm.get_field("commission_by_customer_type")?.grid;
			if (!grid) {
				return;
			}
			grid.update_docfield_property("customer_type", "options", options);
		},
	});
}
