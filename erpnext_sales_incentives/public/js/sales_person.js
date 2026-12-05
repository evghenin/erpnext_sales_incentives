frappe.ui.form.on("Sales Person", {
	refresh(frm) {
		frm._incentive_root_unlocked = false;
		sync_customer_type_options(frm);
		// After ERPNext set_root_readonly() in the same refresh cycle.
		setTimeout(() => unlock_incentive_fields_for_root(frm), 0);
	},
});

function unlock_incentive_fields_for_root(frm) {
	// ERPNext set_root_readonly() strips write on the root node (no parent).
	// That locks Auto Assign and hides Add Row on Commission by Customer Type
	// after our async grid options refresh. Restore write for incentive setup.
	if (!frm?.doc || frm.doc.parent_sales_person || frm.doc.__islocal) {
		return;
	}
	if (!frappe.model.can_write(frm.doctype)) {
		return;
	}

	frm.perm = frappe.perm.get_perm(frm.doctype);
	frm.set_df_property("auto_assign_own_transactions", "read_only", 0);
	frm.set_df_property("commission_by_customer_type", "read_only", 0);
	frm.refresh_field("auto_assign_own_transactions");
	frm.refresh_field("commission_by_customer_type");
	frm.toolbar?.refresh();

	if (!frm._incentive_root_unlocked) {
		frm.dashboard.clear_headline();
		frm.set_intro(__("This is a root sales person. Sales Incentive fields can still be edited."));
		frm._incentive_root_unlocked = true;
	}
}

function sync_customer_type_options(frm) {
	frappe.call({
		method: "erpnext_sales_incentives.sales_incentives.sales_team.get_customer_type_select_options",
		callback(r) {
			const options = (r.message || []).join("\n");
			const grid = frm.get_field("commission_by_customer_type")?.grid;
			if (!grid) {
				return;
			}
			// Keep root write so update_docfield_property → grid.refresh
			// does not flip the table to Read and hide Add Row.
			unlock_incentive_fields_for_root(frm);
			grid.update_docfield_property("customer_type", "options", options);
		},
	});
}
