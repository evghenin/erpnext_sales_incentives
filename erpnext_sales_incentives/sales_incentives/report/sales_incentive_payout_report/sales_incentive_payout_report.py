# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder import Criterion
from frappe.query_builder.functions import Sum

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
				"label": _("Total Incentive Amount"),
				"fieldname": "total_incentive_amount",
				"fieldtype": "Currency",
				"width": 170,
			},
		]

	return [
		{
			"label": _("Sales Incentive Payout"),
			"fieldname": "sales_incentive_payout",
			"fieldtype": "Link",
			"options": "Sales Incentive Payout",
			"width": 170,
		},
		{
			"label": _("Posting Date"),
			"fieldname": "posting_date",
			"fieldtype": "Date",
			"width": 110,
		},
		{
			"label": _("Sales Person"),
			"fieldname": "sales_person",
			"fieldtype": "Link",
			"options": "Sales Person",
			"width": 160,
		},
		{
			"label": _("Employee"),
			"fieldname": "employee",
			"fieldtype": "Data",
			"width": 120,
		},
		{
			"label": _("Company"),
			"fieldname": "company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 140,
		},
		{
			"label": _("Total Incentive Amount"),
			"fieldname": "total_incentive_amount",
			"fieldtype": "Currency",
			"width": 170,
		},
		{
			"label": _("Journal Entry"),
			"fieldname": "journal_entry",
			"fieldtype": "Link",
			"options": "Journal Entry",
			"width": 150,
		},
	]


def get_data(filters):
	sip = frappe.qb.DocType("Sales Incentive Payout")
	conditions = get_conditions(sip, filters)

	if filters.group_by == "Sales Person":
		return (
			frappe.qb.from_(sip)
			.select(
				sip.sales_person,
				Sum(sip.total_incentive_amount).as_("total_incentive_amount"),
			)
			.where(Criterion.all(conditions))
			.groupby(sip.sales_person)
			.orderby(sip.sales_person)
		).run(as_dict=True)

	return (
		frappe.qb.from_(sip)
		.select(
			sip.name.as_("sales_incentive_payout"),
			sip.posting_date,
			sip.sales_person,
			sip.employee,
			sip.company,
			sip.total_incentive_amount,
			sip.journal_entry,
		)
		.where(Criterion.all(conditions))
		.orderby(sip.posting_date)
		.orderby(sip.name)
	).run(as_dict=True)


def get_conditions(sip, filters):
	conditions = [sip.docstatus == 1, sip.company == filters.company]

	if filters.get("from_date") and filters.get("to_date"):
		conditions.append(sip.posting_date.between(filters.from_date, filters.to_date))
	elif filters.get("from_date"):
		conditions.append(sip.posting_date >= filters.from_date)
	elif filters.get("to_date"):
		conditions.append(sip.posting_date <= filters.to_date)

	if filters.get("sales_person"):
		conditions.append(sip.sales_person.isin(get_sales_person_names(filters.sales_person)))

	return conditions
