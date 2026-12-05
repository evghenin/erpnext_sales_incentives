# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder import Criterion

from erpnext_sales_incentives.sales_incentives.utils import get_sales_person_names

ALLOWED_DOCTYPES = ("Sales Order", "Sales Invoice")
ALLOWED_PAYOUT_STATUS = ("", "Unpaid", "Paid", "All")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data


def validate_filters(filters):
	if filters.get("doc_type") not in ALLOWED_DOCTYPES:
		frappe.throw(_("{0} or {1} are the only allowed options.").format(*ALLOWED_DOCTYPES))

	if not filters.get("company"):
		frappe.throw(_("Company is required."))

	payout_status = filters.get("payout_status") or "All"
	if payout_status not in ALLOWED_PAYOUT_STATUS:
		frappe.throw(_("Payout Status must be Unpaid, Paid, or All."))
	filters.payout_status = payout_status


def get_columns(filters):
	document_fieldname = frappe.scrub(filters.doc_type)

	return [
		{
			"label": _(filters.doc_type),
			"fieldname": document_fieldname,
			"fieldtype": "Link",
			"options": filters.doc_type,
			"width": 150,
		},
		{
			"label": _("Posting Date"),
			"fieldname": "posting_date",
			"fieldtype": "Date",
			"width": 110,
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
			"label": _("Contribution %"),
			"fieldname": "allocated_percentage",
			"fieldtype": "Percent",
			"width": 120,
		},
		{
			"label": _("Commission Rate %"),
			"fieldname": "commission_rate",
			"fieldtype": "Percent",
			"width": 130,
		},
		{
			"label": _("Commission Base Amount"),
			"fieldname": "allocated_amount",
			"fieldtype": "Currency",
			"width": 150,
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
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def get_data(filters):
	dt = frappe.qb.DocType(filters.doc_type)
	st = frappe.qb.DocType("Sales Team")
	date_field = dt.transaction_date if filters.doc_type == "Sales Order" else dt.posting_date
	conditions = get_conditions(dt, st, filters, date_field)

	rows = (
		frappe.qb.from_(dt)
		.join(st)
		.on(st.parent == dt.name)
		.select(
			dt.name.as_(frappe.scrub(filters.doc_type)),
			date_field.as_("posting_date"),
			dt.customer,
			st.sales_person,
			st.allocated_percentage,
			st.commission_rate,
			st.allocated_amount,
			st.incentives,
			st.sales_incentive_payout,
			dt.currency,
		)
		.where(Criterion.all(conditions))
		.orderby(date_field)
		.orderby(dt.name)
		.orderby(st.sales_person)
	).run(as_dict=True)

	return rows


def get_conditions(dt, st, filters, date_field):
	conditions = [dt.docstatus == 1, st.parenttype == filters.doc_type, dt.company == filters.company]

	if filters.get("from_date") and filters.get("to_date"):
		conditions.append(date_field.between(filters.from_date, filters.to_date))
	elif filters.get("from_date"):
		conditions.append(date_field >= filters.from_date)
	elif filters.get("to_date"):
		conditions.append(date_field <= filters.to_date)

	if filters.get("customer"):
		conditions.append(dt.customer == filters.customer)

	if filters.get("sales_person"):
		conditions.append(st.sales_person.isin(get_sales_person_names(filters.sales_person)))

	payout_status = filters.get("payout_status") or "All"
	if payout_status == "Unpaid":
		conditions.append((st.sales_incentive_payout.isnull()) | (st.sales_incentive_payout == ""))
	elif payout_status == "Paid":
		conditions.append(st.sales_incentive_payout.isnotnull())
		conditions.append(st.sales_incentive_payout != "")

	return conditions
