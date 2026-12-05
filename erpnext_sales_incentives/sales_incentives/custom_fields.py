# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import (
	delete_property_setter,
	make_property_setter,
)

CUSTOM_FIELDS = {
	"Sales Person": [
		{
			"fieldname": "auto_assign_own_transactions",
			"fieldtype": "Check",
			"label": "Auto Assign 100% on Own Orders and Invoices",
			"insert_after": "enabled",
			"default": "0",
			"description": (
				"When this user's Employee account creates a Sales Order or Sales Invoice "
				"and Sales Team is empty, add this Sales Person with 100% contribution."
			),
		},
		{
			"fieldname": "commission_by_customer_type_section",
			"fieldtype": "Section Break",
			"label": "Commission by Customer Type",
			"insert_after": "department",
			"description": (
				"Overrides Sales Person Commission Rate for a customer of this type. "
				"When no row matches, the Sales Person Commission Rate is used."
			),
		},
		{
			"fieldname": "commission_by_customer_type",
			"fieldtype": "Table",
			"label": "Commission by Customer Type",
			"options": "Sales Person Commission Rate",
			"insert_after": "commission_by_customer_type_section",
		},
	],
	"Company": [
		{
			"fieldname": "sales_incentive_defaults_section",
			"fieldtype": "Section Break",
			"label": "Sales Incentive Defaults",
			"insert_after": "default_finance_book",
		},
		{
			"fieldname": "sales_incentive_source_account",
			"fieldtype": "Link",
			"label": "Sales Incentive Source Account",
			"options": "Account",
			"insert_after": "sales_incentive_defaults_section",
			"ignore_user_permissions": 1,
			"description": "Credit account for sales incentive Journal Entry. Must be an Asset account.",
		},
		{
			"fieldname": "sales_incentive_target_account",
			"fieldtype": "Link",
			"label": "Sales Incentive Target Account",
			"options": "Account",
			"insert_after": "sales_incentive_source_account",
			"ignore_user_permissions": 1,
			"description": "Debit account for sales incentive Journal Entry. Must be an Expense account.",
		},
	],
	"Sales Team": [
		{
			"fieldname": "sales_incentive_payout",
			"fieldtype": "Link",
			"label": "Sales Incentive Payout",
			"options": "Sales Incentive Payout",
			"insert_after": "incentives",
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"search_index": 1,
		},
	],
}


# Auto-filled rates must persist on Update After Submit; field stays read_only in UI.
PROPERTY_SETTERS = (
	("Sales Team", "commission_rate", "allow_on_submit", "1", "Check"),
)


def ensure_custom_fields():
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True, update=True)
	ensure_property_setters()


def ensure_property_setters():
	# Drop a prior unlock if migrate already applied read_only=0.
	delete_property_setter("Sales Team", property="read_only", field_name="commission_rate")

	for doctype, fieldname, prop, value, property_type in PROPERTY_SETTERS:
		delete_property_setter(doctype, property=prop, field_name=fieldname)
		make_property_setter(
			doctype,
			fieldname,
			prop,
			value,
			property_type,
			validate_fields_for_doctype=False,
		)
	frappe.clear_cache(doctype="Sales Team")
