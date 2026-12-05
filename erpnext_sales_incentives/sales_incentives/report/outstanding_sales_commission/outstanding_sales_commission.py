# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder import Criterion
from frappe.utils import flt

from erpnext_sales_incentives.sales_incentives.utils import get_sales_person_names

ALLOWED_GROUP_BY = ("", "Sales Person")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)
	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data


def validate_filters(filters):
	if not filters.get("company"):
		frappe.throw(_("Company is required."))

	group_by = filters.get("group_by") or ""
	if group_by not in ALLOWED_GROUP_BY:
		frappe.throw(_("Group By must be blank or Sales Person."))
	filters.group_by = group_by

	if filters.get("from_date") and filters.get("to_date") and filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date."))


def get_columns(filters):
	if filters.group_by == "Sales Person":
		return [
			{
				"label": _("Sales Person"),
				"fieldname": "sales_person",
				"fieldtype": "Link",
				"options": "Sales Person",
				"width": 180,
			},
			{
				"label": _("Accrued"),
				"fieldname": "accrued",
				"fieldtype": "Currency",
				"width": 130,
			},
			{
				"label": _("Paid"),
				"fieldname": "paid",
				"fieldtype": "Currency",
				"width": 130,
			},
			{
				"label": _("Outstanding"),
				"fieldname": "outstanding",
				"fieldtype": "Currency",
				"width": 130,
			},
		]

	return [
		{
			"label": _("Sales Invoice"),
			"fieldname": "sales_invoice",
			"fieldtype": "Link",
			"options": "Sales Invoice",
			"width": 150,
		},
		{
			"label": _("Posting Date"),
			"fieldname": "posting_date",
			"fieldtype": "Date",
			"width": 110,
		},
		{
			"label": _("Is Return"),
			"fieldname": "is_return",
			"fieldtype": "Check",
			"width": 90,
		},
		{
			"label": _("Customer"),
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 150,
		},
		{
			"label": _("Sales Person"),
			"fieldname": "sales_person",
			"fieldtype": "Link",
			"options": "Sales Person",
			"width": 160,
		},
		{
			"label": _("Commission"),
			"fieldname": "incentives",
			"fieldtype": "Currency",
			"width": 130,
		},
		{
			"label": _("Sales Incentive Payout"),
			"fieldname": "sales_incentive_payout",
			"fieldtype": "Link",
			"options": "Sales Incentive Payout",
			"width": 170,
		},
		{
			"label": _("Outstanding"),
			"fieldname": "outstanding",
			"fieldtype": "Currency",
			"width": 130,
		},
		{
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def get_data(filters):
	rows = fetch_rows(filters)
	if filters.group_by == "Sales Person":
		return aggregate_by_sales_person(rows)
	return rows


def fetch_rows(filters):
	si = frappe.qb.DocType("Sales Invoice")
	st = frappe.qb.DocType("Sales Team")
	conditions = [
		si.docstatus == 1,
		st.parenttype == "Sales Invoice",
		si.company == filters.company,
		st.incentives != 0,
	]

	if filters.get("from_date") and filters.get("to_date"):
		conditions.append(si.posting_date.between(filters.from_date, filters.to_date))
	elif filters.get("from_date"):
		conditions.append(si.posting_date >= filters.from_date)
	elif filters.get("to_date"):
		conditions.append(si.posting_date <= filters.to_date)

	if filters.get("customer"):
		conditions.append(si.customer == filters.customer)

	if filters.get("sales_person"):
		conditions.append(st.sales_person.isin(get_sales_person_names(filters.sales_person)))

	raw = (
		frappe.qb.from_(si)
		.join(st)
		.on(st.parent == si.name)
		.select(
			si.name.as_("sales_invoice"),
			si.posting_date,
			si.is_return,
			si.customer,
			st.sales_person,
			st.incentives,
			st.sales_incentive_payout,
			si.currency,
		)
		.where(Criterion.all(conditions))
		.orderby(si.posting_date)
		.orderby(si.name)
		.orderby(st.sales_person)
	).run(as_dict=True)

	for row in raw:
		# Paid rows have zero outstanding; unpaid (including return clawbacks) keep incentives.
		row.outstanding = 0 if row.sales_incentive_payout else flt(row.incentives)

	return raw


def aggregate_by_sales_person(rows):
	totals = {}
	for row in rows:
		bucket = totals.setdefault(
			row.sales_person,
			frappe._dict(sales_person=row.sales_person, accrued=0, paid=0, outstanding=0),
		)
		amount = flt(row.incentives)
		bucket.accrued += amount
		if row.sales_incentive_payout:
			bucket.paid += amount
		else:
			bucket.outstanding += amount

	return sorted(totals.values(), key=lambda row: row.sales_person or "")
