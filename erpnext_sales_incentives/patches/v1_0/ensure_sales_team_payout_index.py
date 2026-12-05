# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""Ensure Sales Team.sales_incentive_payout is indexed for claim lookups."""
	if frappe.db.has_index("tabSales Team", "sales_incentive_payout"):
		return

	frappe.db.add_index("Sales Team", ["sales_incentive_payout"], index_name="sales_incentive_payout")
