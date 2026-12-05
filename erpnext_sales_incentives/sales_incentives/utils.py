# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe


def get_sales_person_names(sales_person):
	"""Expand a Sales Person (or group) to leaf/descendant names via nested set."""
	sales_person_doc = frappe.db.get_value(
		"Sales Person", sales_person, ["name", "is_group", "lft", "rgt"], as_dict=True
	)
	if not sales_person_doc:
		return [sales_person]

	if not sales_person_doc.is_group:
		return [sales_person_doc.name]

	return frappe.get_all(
		"Sales Person",
		filters={"lft": [">=", sales_person_doc.lft], "rgt": ["<=", sales_person_doc.rgt]},
		pluck="name",
	)


def get_customer_type_options():
	"""Return Customer.customer_type options so commission rules stay in sync."""
	meta = frappe.get_meta("Customer")
	field = meta.get_field("customer_type")
	if not field or not field.options:
		return ["Company", "Individual", "Partnership"]
	return [opt.strip() for opt in field.options.split("\n") if opt.strip()]


def sync_customer_type_options():
	"""Keep Sales Person Commission Rate.customer_type options aligned with Customer."""
	options = "\n".join(get_customer_type_options())
	current = frappe.db.get_value(
		"DocField",
		{"parent": "Sales Person Commission Rate", "fieldname": "customer_type"},
		"options",
	)
	if current == options:
		return

	frappe.db.set_value(
		"DocField",
		{"parent": "Sales Person Commission Rate", "fieldname": "customer_type"},
		"options",
		options,
		update_modified=False,
	)
	frappe.clear_cache(doctype="Sales Person Commission Rate")
