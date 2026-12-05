# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe

from erpnext_sales_incentives.sales_incentives.custom_fields import CUSTOM_FIELDS


def before_uninstall():
	remove_custom_fields()


def remove_custom_fields():
	for doctype, fields in CUSTOM_FIELDS.items():
		for field in fields:
			fieldname = field.get("fieldname")
			if not fieldname:
				continue
			name = f"{doctype}-{fieldname}"
			if frappe.db.exists("Custom Field", name):
				frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
