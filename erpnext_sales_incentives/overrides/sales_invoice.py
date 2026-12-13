# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice as ERPNextSalesInvoice

from erpnext_sales_incentives.sales_incentives.sales_team import apply_customer_type_rates


def get_sales_invoice_base():
	"""Keep POS Next customizations when that app is installed on this site."""
	try:
		pos_next_installed = "pos_next" in (frappe.get_installed_apps() or [])
	except Exception:
		pos_next_installed = False

	if pos_next_installed:
		from pos_next.overrides.sales_invoice import CustomSalesInvoice

		return CustomSalesInvoice

	return ERPNextSalesInvoice


class SalesInvoice(get_sales_invoice_base()):
	def calculate_contribution(self):
		super().calculate_contribution()
		if self.get("is_return"):
			return
		apply_customer_type_rates(self)
