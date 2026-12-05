# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.utils import flt


@frappe.whitelist()
def unpaid_sales_commission():
	company = frappe.defaults.get_user_default("Company")
	amount = frappe.db.sql(
		"""
		select coalesce(sum(st.incentives), 0)
		from `tabSales Invoice` si
		inner join `tabSales Team` st
			on st.parent = si.name
			and st.parenttype = 'Sales Invoice'
		where si.docstatus = 1
			and ifnull(st.incentives, 0) != 0
			and ifnull(st.sales_incentive_payout, '') = ''
			and (%(company)s is null or si.company = %(company)s)
		""",
		{"company": company},
	)[0][0]

	return {
		"value": flt(amount),
		"fieldtype": "Currency",
		"route": ["query-report", "Outstanding Sales Commission"],
		"route_options": {"company": company} if company else {},
	}
