frappe.ui.form.on("Sales Incentive Payout", {
	onload(frm) {
		if (frm.is_new()) {
			clear_empty_references(frm);
			set_default_company(frm);
			if (!frm.doc.posting_date) {
				frm.set_value("posting_date", frappe.datetime.get_today());
			}
		}
	},

	refresh(frm) {
		set_account_queries(frm);
		toggle_account_fields(frm);
		add_payment_entry_button(frm);

		if (frm.doc.docstatus !== 0) {
			return;
		}

		frm.get_field("references").grid.cannot_add_rows = true;

		if (frm.is_new()) {
			clear_empty_references(frm);
		}

		frm.add_custom_button(__("Get Sales Invoices"), () => {
			if (!frm.doc.sales_person) {
				frappe.msgprint(__("Select a Sales Person first."));
				return;
			}

			open_get_sales_dialog(frm);
		});

		if (!frm.is_new() && (frm.doc.references || []).length) {
			frm.add_custom_button(__("Refresh Amounts"), () => refresh_reference_amounts(frm));
		}
	},

	company(frm) {
		set_account_queries(frm);
		set_accounts_from_company(frm);
	},
});

function add_payment_entry_button(frm) {
	if (frm.doc.docstatus !== 1 || frm.doc.payment_entry || !frm.doc.journal_entry) {
		return;
	}

	frappe.db.get_value("Account", frm.doc.source_account, "account_type").then((r) => {
		if ((r.message || {}).account_type !== "Payable") {
			return;
		}
		frm.add_custom_button(__("Create Payment Entry"), () => create_payment_entry(frm));
	});
}

function create_payment_entry(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Create Payment Entry"),
		fields: [
			{
				fieldname: "paid_from",
				fieldtype: "Link",
				label: __("Paid From (Bank/Cash)"),
				options: "Account",
				reqd: 1,
				get_query: () => ({
					filters: {
						company: frm.doc.company,
						is_group: 0,
						account_type: ["in", ["Bank", "Cash"]],
					},
				}),
			},
			{
				fieldname: "reference_no",
				fieldtype: "Data",
				label: __("Cheque/Reference No"),
			},
			{
				fieldname: "reference_date",
				fieldtype: "Date",
				label: __("Cheque/Reference Date"),
				default: frm.doc.posting_date,
			},
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			frappe.call({
				method: "erpnext_sales_incentives.sales_incentives.doctype.sales_incentive_payout.sales_incentive_payout.create_payment_entry",
				args: {
					payout: frm.doc.name,
					paid_from: values.paid_from,
					reference_no: values.reference_no,
					reference_date: values.reference_date,
				},
				freeze: true,
				callback(r) {
					if (!r.exc && r.message) {
						dialog.hide();
						frm.reload_doc();
						frappe.set_route("Form", "Payment Entry", r.message);
					}
				},
			});
		},
	});
	dialog.show();
}

function set_default_company(frm) {
	if (frm.doc.company) {
		set_accounts_from_company(frm);
		return;
	}

	const user_default = frappe.defaults.get_user_default("Company");
	if (user_default) {
		frm.set_value("company", user_default);
		return;
	}

	frappe.db.get_list("Company", { fields: ["name"], limit: 2 }).then((companies) => {
		if (companies.length === 1) {
			frm.set_value("company", companies[0].name);
		}
	});
}

function set_accounts_from_company(frm) {
	if (!frm.doc.company) {
		return;
	}

	frappe.db
		.get_value("Company", frm.doc.company, [
			"sales_incentive_source_account",
			"sales_incentive_target_account",
		])
		.then((r) => {
			const values = r.message || {};
			if (values.sales_incentive_source_account) {
				frm.set_value("source_account", values.sales_incentive_source_account);
			}
			if (values.sales_incentive_target_account) {
				frm.set_value("target_account", values.sales_incentive_target_account);
			}
		});
}

function set_account_queries(frm) {
	frm.set_query("source_account", () => ({
		filters: {
			company: frm.doc.company,
			is_group: 0,
			root_type: "Asset",
		},
	}));
	frm.set_query("target_account", () => ({
		filters: {
			company: frm.doc.company,
			is_group: 0,
			root_type: "Expense",
		},
	}));
}

function toggle_account_fields(frm) {
	const editable = frm.doc.docstatus === 0;
	frm.set_df_property("source_account", "read_only", !editable);
	frm.set_df_property("target_account", "read_only", !editable);
}

function refresh_reference_amounts(frm) {
	frappe.call({
		method: "erpnext_sales_incentives.sales_incentives.doctype.sales_incentive_payout.sales_incentive_payout.refresh_reference_amounts",
		args: { payout: frm.doc.name },
		freeze: true,
		freeze_message: __("Refreshing amounts..."),
		callback(r) {
			if (!r.exc) {
				frm.reload_doc();
			}
		},
	});
}

function clear_empty_references(frm) {
	const rows = [...(frm.doc.references || [])];
	const empty_rows = rows.filter((row) => !row.sales_invoice && !flt(row.incentive_amount));
	if (!empty_rows.length) {
		return;
	}

	empty_rows.forEach((row) => {
		frm.get_field("references").grid.grid_rows_by_docname[row.name]?.remove();
	});
	frm.refresh_field("references");
}

function open_get_sales_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Get Sales Invoices"),
		size: "extra-large",
		fields: [
			{
				fieldname: "date_from",
				fieldtype: "Date",
				label: __("Date From"),
				default: erpnext.utils.get_fiscal_year(frappe.datetime.get_today(), true)[1],
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "date_to",
				fieldtype: "Date",
				label: __("Date To"),
				default: frappe.datetime.get_today(),
			},
			{ fieldtype: "Section Break" },
			{
				fieldname: "results_html",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Add Selected"),
		primary_action() {
			add_selected_rows(frm, dialog);
		},
	});

	let results = [];
	let datatable = null;
	let dialog_ready = false;
	let pending_rows = null;

	const wrapper = dialog.fields_dict.results_html.$wrapper;
	wrapper.html(`
		<style>
			.sales-incentive-payout-results {
				width: 100%;
			}
			.sales-incentive-payout-results .datatable {
				width: 100%;
				margin-left: 0;
			}
			.sales-incentive-payout-results .dt-header,
			.sales-incentive-payout-results .dt-scrollable,
			.sales-incentive-payout-results .dt-row {
				width: 100% !important;
			}
			.sales-incentive-payout-results .dt-scrollable {
				height: 70px !important;
				max-height: 280px !important;
				min-height: 0 !important;
			}
		</style>
		<div class="sales-incentive-payout-results mt-2"></div>
	`);
	const tableContainer = wrapper.find(".sales-incentive-payout-results");

	// Integer parts for layout: "ratio" — fills the dialog width proportionally.
	const columns = [
		{ id: "sales_invoice", name: __("Sales Invoice"), width: 3, editable: false, resizable: false },
		{ id: "posting_date", name: __("Posting Date"), width: 2, editable: false, resizable: false },
		{ id: "customer", name: __("Customer"), width: 3, editable: false, resizable: false },
		{ id: "allocated_percentage", name: __("Contribution %"), width: 2, editable: false, resizable: false },
		{ id: "commission_rate", name: __("Commission Rate %"), width: 2, editable: false, resizable: false },
		{ id: "commission_base_amount", name: __("Commission Base Amount"), width: 3, editable: false, resizable: false },
		{ id: "incentive_amount", name: __("Incentive Amount"), width: 2, editable: false, resizable: false },
	];

	const get_local_keys = () =>
		new Set((frm.doc.references || []).map((row) => row.sales_invoice).filter(Boolean));

	const destroy_datatable = () => {
		if (datatable) {
			datatable.destroy();
			datatable = null;
		}
	};

	const fit_datatable = () => {
		if (!datatable) {
			return;
		}

		datatable.setDimensions();

		const height = Math.min(Math.max(results.length, 1) * 35 + 2, 280);
		const $root = tableContainer.find(".datatable");
		const scrollable = tableContainer.find(".dt-scrollable").get(0);
		const header = tableContainer.find(".dt-header").get(0);

		$root.css("width", "100%");
		if (header) {
			header.style.setProperty("width", "100%", "important");
		}
		if (scrollable) {
			scrollable.style.setProperty("width", "100%", "important");
			scrollable.style.setProperty("height", `${height}px`, "important");
			scrollable.style.setProperty("max-height", "280px", "important");
			scrollable.style.setProperty("min-height", "0", "important");
			scrollable.style.overflowY = results.length > 8 ? "auto" : "hidden";
			scrollable.style.overflowX = "hidden";
		}

		// Keep header / filter / body rows at the same computed width.
		tableContainer.find(".dt-row").css("width", "100%");
	};

	const build_datatable = () => {
		destroy_datatable();
		tableContainer.empty();

		if (!results.length) {
			tableContainer.html(
				`<div class="text-muted py-3">${__("No available invoices found.")}</div>`
			);
			return;
		}

		datatable = new frappe.DataTable(tableContainer.get(0), {
			columns,
			data: results.map((row) => [
				row.sales_invoice,
				row.posting_date,
				row.customer,
				row.allocated_percentage,
				row.commission_rate,
				row.commission_base_amount,
				row.incentive_amount,
			]),
			layout: "ratio",
			inlineFilters: true,
			serialNoColumn: false,
			checkboxColumn: true,
			cellHeight: 35,
			noDataMessage: __("No Data"),
			disableReorderColumn: true,
		});

		// Ratio widths need the final modal width; recalc after layout settles.
		requestAnimationFrame(() => fit_datatable());
		setTimeout(fit_datatable, 200);
	};

	const render_results = (rows) => {
		const existing = get_local_keys();
		results = (rows || []).filter((row) => !existing.has(row.sales_invoice));

		if (!dialog_ready) {
			pending_rows = results;
			return;
		}

		build_datatable();
	};

	const load_results = () => {
		const from_date = dialog.get_value("date_from");
		const to_date = dialog.get_value("date_to");

		destroy_datatable();
		tableContainer.html(`<div class="text-muted py-3">${__("Loading...")}</div>`);

		frappe.call({
			method: "erpnext_sales_incentives.sales_incentives.doctype.sales_incentive_payout.sales_incentive_payout.get_available_sales_documents",
			args: {
				sales_person: frm.doc.sales_person,
				from_date,
				to_date,
				company: frm.doc.company,
				payout: frm.is_new() ? null : frm.doc.name,
			},
			callback(r) {
				render_results(r.message || []);
			},
		});
	};

	["date_from", "date_to"].forEach((fieldname) => {
		dialog.fields_dict[fieldname].df.onchange = load_results;
	});

	dialog.$wrapper.one("shown.bs.modal", () => {
		dialog_ready = true;
		if (pending_rows !== null) {
			results = pending_rows;
			pending_rows = null;
			build_datatable();
		}
	});

	dialog.show();
	load_results();

	function add_selected_rows(frm, dialog) {
		if (!datatable) {
			frappe.msgprint(__("No invoices are available to add."));
			return;
		}

		const checkedIndexes = datatable.rowmanager.getCheckedRows();
		if (!checkedIndexes.length) {
			frappe.msgprint(__("Select at least one Sales Invoice."));
			return;
		}

		const existing = new Set(
			(frm.doc.references || []).map((row) => row.sales_invoice).filter(Boolean)
		);

		checkedIndexes.forEach((index) => {
			const selected = results[index];
			if (!selected || existing.has(selected.sales_invoice)) {
				return;
			}

			frm.add_child("references", {
				sales_invoice: selected.sales_invoice,
				posting_date: selected.posting_date,
				customer: selected.customer,
				allocated_percentage: selected.allocated_percentage,
				commission_rate: selected.commission_rate,
				commission_base_amount: selected.commission_base_amount,
				incentive_amount: selected.incentive_amount,
				currency: selected.currency,
			});
			existing.add(selected.sales_invoice);
		});

		frm.refresh_field("references");
		dialog.hide();
	}
}
