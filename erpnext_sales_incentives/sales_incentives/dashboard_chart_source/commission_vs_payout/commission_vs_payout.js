frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Commission vs Payout"] = {
	method: "erpnext_sales_incentives.sales_incentives.dashboard_chart_source.commission_vs_payout.commission_vs_payout.get",
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
		},
	],
};
