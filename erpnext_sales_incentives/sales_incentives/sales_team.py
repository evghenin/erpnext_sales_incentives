# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import flt

from erpnext_sales_incentives.sales_incentives.utils import get_customer_type_options

LOCKED_SALES_TEAM_FIELDS = (
	"sales_person",
	"allocated_percentage",
	"commission_rate",
	"allocated_amount",
	"incentives",
)


def apply_sales_incentives(doc, method=None):
	"""Fill an empty sales team and apply customer-type commission rates.

	ERPNext still calculates allocated_amount and incentives in
	calculate_contribution on draft save/submit. After submit this still sets
	commission_rate (and incentives when allocated_amount is present).
	"""
	if doc.get("is_return"):
		return

	# Auto-assign only on draft; rates apply on draft and update-after-submit.
	if doc.docstatus == 0:
		assign_own_sales_person(doc)

	apply_customer_type_rates(doc)


def validate_locked_sales_team(doc, method=None):
	if doc.is_new() or doc.get("is_return"):
		return

	previous_rows = {
		row.name: row
		for row in frappe.get_all(
			"Sales Team",
			filters={"parenttype": doc.doctype, "parent": doc.name},
			fields=[
				"name",
				"sales_person",
				"allocated_percentage",
				"commission_rate",
				"allocated_amount",
				"incentives",
				"sales_incentive_payout",
			],
		)
	}
	if not previous_rows:
		return

	current_by_name = {row.name: row for row in doc.get("sales_team") or [] if row.name}

	for row_name, previous in previous_rows.items():
		if not previous.sales_incentive_payout:
			continue

		current = current_by_name.get(row_name)
		if not current:
			frappe.throw(
				_(
					"Sales Team row for {0} is linked to Sales Incentive Payout {1} and cannot be removed."
				).format(previous.sales_person, previous.sales_incentive_payout)
			)

		for fieldname in LOCKED_SALES_TEAM_FIELDS:
			if field_changed(previous.get(fieldname), current.get(fieldname), fieldname):
				frappe.throw(
					_(
						"Sales Team row for {0} is linked to Sales Incentive Payout {1} and cannot be edited."
					).format(previous.sales_person, previous.sales_incentive_payout)
				)


def prevent_cancel_with_sales_incentive_payout(doc, method=None):
	linked = get_linked_payouts(doc)
	if linked:
		frappe.throw(
			_(
				"Cannot cancel {0} {1} because Sales Team rows are linked to Sales Incentive Payout {2}. "
				"Cancel the payout first."
			).format(doc.doctype, doc.name, ", ".join(sorted(linked)))
		)


def prevent_return_against_paid_incentive(doc, method=None):
	"""Block credit notes against invoices whose incentives were already paid out."""
	if not doc.get("is_return") or not doc.get("return_against"):
		return

	linked = {
		row.sales_incentive_payout
		for row in frappe.get_all(
			"Sales Team",
			filters={
				"parenttype": "Sales Invoice",
				"parent": doc.return_against,
				"sales_incentive_payout": ["is", "set"],
			},
			fields=["sales_incentive_payout"],
		)
		if row.sales_incentive_payout
	}
	if linked:
		frappe.throw(
			_(
				"Cannot create a return against Sales Invoice {0} because Sales Team incentives "
				"are linked to Sales Incentive Payout {1}. Cancel the payout first."
			).format(doc.return_against, ", ".join(sorted(linked)))
		)


def get_linked_payouts(doc):
	linked = {
		row.sales_incentive_payout
		for row in (doc.get("sales_team") or [])
		if row.get("sales_incentive_payout")
	}
	if linked:
		return linked

	return {
		row.sales_incentive_payout
		for row in frappe.get_all(
			"Sales Team",
			filters={
				"parenttype": doc.doctype,
				"parent": doc.name,
				"sales_incentive_payout": ["is", "set"],
			},
			fields=["sales_incentive_payout"],
		)
		if row.sales_incentive_payout
	}


def field_changed(previous, current, fieldname):
	if fieldname in ("allocated_percentage", "commission_rate", "allocated_amount", "incentives"):
		return flt(previous) != flt(current)
	return (previous or "") != (current or "")


def validate_sales_person(doc, method=None):
	# ERPNext SalesPerson.validate sets empty parent to get_root_of().
	# On the root document that is self and triggers NestedSetRecursionError on save.
	if doc.parent_sales_person and doc.parent_sales_person == doc.name:
		doc.parent_sales_person = ""

	allowed_types = set(get_customer_type_options())
	seen = set()
	for row in doc.get("commission_by_customer_type") or []:
		if not row.customer_type:
			continue
		if allowed_types and row.customer_type not in allowed_types:
			frappe.throw(
				_("Customer Type {0} is not a valid Customer Type. Allowed values: {1}.").format(
					row.customer_type, ", ".join(sorted(allowed_types))
				)
			)
		if row.customer_type in seen:
			frappe.throw(
				_("Customer Type {0} is already used in Commission by Customer Type.").format(
					row.customer_type
				)
			)
		seen.add(row.customer_type)
		rate = flt(row.commission_rate)
		if rate < 0 or rate > 100:
			frappe.throw(
				_("Commission Rate for Customer Type {0} must be between 0 and 100.").format(
					row.customer_type
				)
			)


def assign_own_sales_person(doc):
	if doc.get("sales_team"):
		return

	match = get_auto_assign_sales_person()
	if not match:
		return

	doc.append(
		"sales_team",
		{
			"sales_person": match.name,
			"allocated_percentage": 100,
			"commission_rate": match.commission_rate,
		},
	)


def apply_customer_type_rates(doc):
	if not doc.get("customer") or not doc.get("sales_team"):
		return

	customer_type = frappe.db.get_value("Customer", doc.customer, "customer_type")
	if not customer_type:
		return

	sales_persons = list({row.sales_person for row in doc.sales_team if row.sales_person})
	if not sales_persons:
		return

	rates = commission_rates_for(sales_persons, customer_type)
	for row in doc.sales_team:
		if row.get("sales_incentive_payout"):
			continue
		if row.sales_person in rates:
			row.commission_rate = rates[row.sales_person]
			_refresh_row_incentives(doc, row)


def _refresh_row_incentives(doc, row):
	"""Recalculate incentives when rate changes (needed after submit; validate skips this)."""
	if not row.get("allocated_amount") or row.commission_rate in (None, ""):
		return
	precision = doc.precision("incentives", row) if hasattr(doc, "precision") else None
	row.incentives = flt(flt(row.allocated_amount) * flt(row.commission_rate) / 100.0, precision)


def get_auto_assign_sales_person(user=None):
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None

	sales_person = DocType("Sales Person")
	employee = DocType("Employee")
	rows = (
		frappe.qb.from_(sales_person)
		.join(employee)
		.on(employee.name == sales_person.employee)
		.select(sales_person.name, sales_person.commission_rate)
		.where(
			(employee.user_id == user)
			& (sales_person.enabled == 1)
			& (sales_person.auto_assign_own_transactions == 1)
		)
	).run(as_dict=True)

	if not rows:
		return None
	if len(rows) > 1:
		frappe.throw(
			_("More than one Sales Person is set to auto-assign for user {0}: {1}.").format(
				user, ", ".join(row.name for row in rows)
			)
		)
	return rows[0]


def commission_rates_for(sales_persons, customer_type):
	if not sales_persons or not customer_type:
		return {}

	rules = frappe.get_all(
		"Sales Person Commission Rate",
		filters={
			"parent": ["in", sales_persons],
			"parenttype": "Sales Person",
			"parentfield": "commission_by_customer_type",
			"customer_type": customer_type,
		},
		fields=["parent", "commission_rate"],
	)
	return {rule.parent: rule.commission_rate for rule in rules}


def commission_rate_for(sales_person, customer_type):
	if not sales_person or not customer_type:
		return None
	return commission_rates_for([sales_person], customer_type).get(sales_person)


@frappe.whitelist()
def get_auto_sales_person(customer=None):
	match = get_auto_assign_sales_person()
	if not match:
		return None

	customer_type = frappe.db.get_value("Customer", customer, "customer_type") if customer else None
	rate = commission_rate_for(match.name, customer_type)
	if rate is None:
		rate = match.commission_rate
	return {"name": match.name, "commission_rate": rate}


@frappe.whitelist()
def get_commission_rate(sales_person, customer):
	"""Return the customer-type rate, or None when the Sales Person default should stay."""
	if not sales_person or not customer:
		return None
	customer_type = frappe.db.get_value("Customer", customer, "customer_type")
	return commission_rate_for(sales_person, customer_type)


@frappe.whitelist()
def get_customer_type_select_options():
	return get_customer_type_options()
