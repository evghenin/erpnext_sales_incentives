frappe.provide("erpnext_sales_incentives");

if (!erpnext_sales_incentives.sales_team_bound) {
	erpnext_sales_incentives.sales_team_bound = true;

	const sales_doctypes = ["Sales Order", "Sales Invoice"];
	const locked_fields = [
		"sales_person",
		"allocated_percentage",
		"commission_rate",
		"allocated_amount",
		"incentives",
		"contact_no",
	];

	sales_doctypes.forEach((doctype) => {
		frappe.ui.form.on(doctype, {
			refresh(frm) {
				erpnext_sales_incentives.lock_paid_sales_team_rows(frm);
			},
			sales_team_on_form_rendered(frm) {
				erpnext_sales_incentives.lock_paid_sales_team_rows(frm);
			},
			customer(frm) {
				// Form handlers run before ERPNext's customer script, which fetches
				// party details. Wait until that request has updated Sales Team.
				setTimeout(() => erpnext_sales_incentives.sync_sales_team(frm), 0);
			},
		});
	});

	frappe.ui.form.on("Sales Team", {
		sales_person(frm, cdt, cdn) {
			if (!sales_doctypes.includes(frm.doc.doctype)) return;
			const row = locals[cdt] && locals[cdt][cdn];
			if (row && row.sales_incentive_payout) return;
			frappe.after_ajax(() => erpnext_sales_incentives.set_commission_rate(frm, cdt, cdn));
		},
		form_render(frm, cdt, cdn) {
			if (!sales_doctypes.includes(frm.doc.doctype)) return;
			erpnext_sales_incentives.lock_paid_sales_team_row(frm, cdt, cdn, locked_fields);
		},
	});
}

erpnext_sales_incentives.lock_paid_sales_team_rows = function (frm) {
	const grid = frm.get_field("sales_team") && frm.get_field("sales_team").grid;
	if (!grid) return;

	(frm.doc.sales_team || []).forEach((row) => {
		erpnext_sales_incentives.lock_paid_sales_team_row(
			frm,
			row.doctype,
			row.name,
			[
				"sales_person",
				"allocated_percentage",
				"commission_rate",
				"allocated_amount",
				"incentives",
				"contact_no",
			]
		);
	});
};

erpnext_sales_incentives.lock_paid_sales_team_row = function (frm, cdt, cdn, locked_fields) {
	const row = locals[cdt] && locals[cdt][cdn];
	const grid = frm.get_field("sales_team") && frm.get_field("sales_team").grid;
	if (!row || !grid) return;

	const grid_row = grid.grid_rows_by_docname && grid.grid_rows_by_docname[cdn];
	if (!grid_row) return;

	const locked = !!row.sales_incentive_payout;
	if (grid_row.toggle_editable) {
		grid_row.toggle_editable("sales_incentive_payout", false);
	}
	locked_fields.forEach((fieldname) => {
		if (!grid_row.toggle_editable) return;
		// Commission Rate is system-filled only; keep it read-only in the UI.
		if (fieldname === "commission_rate") {
			grid_row.toggle_editable(fieldname, false);
			return;
		}
		grid_row.toggle_editable(fieldname, !locked);
	});

	if (grid_row.wrapper) {
		grid_row.wrapper.find(".grid-delete-row, .btn-open-row .grid-duplicate-row").toggle(!locked);
		if (locked) {
			grid_row.wrapper.addClass("sales-team-payout-locked");
		} else {
			grid_row.wrapper.removeClass("sales-team-payout-locked");
		}
	}
};

erpnext_sales_incentives.sync_sales_team = function (frm) {
	if (!frm.doc || frm.doc.docstatus !== 0 || frm.doc.is_return) return;

	let attempts = 0;
	const run = () => {
		if (frm.updating_party_details && attempts < 40) {
			attempts += 1;
			setTimeout(run, 50);
			return;
		}
		if ((frm.doc.sales_team || []).length) {
			(frm.doc.sales_team || []).forEach((row) => {
				if (row.sales_person) {
					erpnext_sales_incentives.set_commission_rate(frm, row.doctype, row.name);
				}
			});
			return;
		}
		if (!frm.doc.customer) return;

		frappe.call({
			method: "erpnext_sales_incentives.sales_incentives.sales_team.get_auto_sales_person",
			args: { customer: frm.doc.customer },
			callback(r) {
				if (!r.message || (frm.doc.sales_team || []).length || frm.doc.docstatus !== 0) return;
				const row = frm.add_child("sales_team", {
					sales_person: r.message.name,
					commission_rate:
						r.message.commission_rate === null || r.message.commission_rate === undefined
							? r.message.commission_rate
							: String(r.message.commission_rate),
				});
				frm.refresh_field("sales_team");
				frappe.model.set_value(row.doctype, row.name, "allocated_percentage", 100);
			},
		});
	};

	frappe.after_ajax(() => run());
};

erpnext_sales_incentives.set_commission_rate = function (frm, cdt, cdn) {
	const row = locals[cdt] && locals[cdt][cdn];
	if (
		!row ||
		!row.sales_person ||
		row.sales_incentive_payout ||
		!frm.doc.customer ||
		frm.doc.docstatus === 2 ||
		frm.doc.is_return
	) {
		return;
	}

	frappe.call({
		method: "erpnext_sales_incentives.sales_incentives.sales_team.get_commission_rate",
		args: {
			sales_person: row.sales_person,
			customer: frm.doc.customer,
		},
		callback(r) {
			if (r.message === undefined || r.message === null || r.message === "") return;
			frappe.model.set_value(cdt, cdn, "commission_rate", String(r.message)).then(() => {
				const current = locals[cdt][cdn];
				if (current && frm.cscript && frm.cscript.calculate_incentive) {
					frm.cscript.calculate_incentive(current);
					frm.refresh_field("sales_team");
				}
			});
		},
	});
};
