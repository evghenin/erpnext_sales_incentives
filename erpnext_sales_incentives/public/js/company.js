frappe.ui.form.on("Company", {
	refresh(frm) {
		frm.set_query("sales_incentive_source_account", () => ({
			filters: {
				company: frm.doc.name,
				is_group: 0,
				root_type: "Asset",
			},
		}));
		frm.set_query("sales_incentive_target_account", () => ({
			filters: {
				company: frm.doc.name,
				is_group: 0,
				root_type: "Expense",
			},
		}));
	},
});
