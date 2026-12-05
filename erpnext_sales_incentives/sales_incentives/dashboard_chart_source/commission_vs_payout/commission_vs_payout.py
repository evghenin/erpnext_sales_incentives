# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, get_first_day, getdate, nowdate
from frappe.utils.dashboard import cache_source
from frappe.utils.dateutils import get_dates_from_timegrain, get_from_date_from_timespan, get_period


@frappe.whitelist()
@cache_source
def get(
	chart_name=None,
	chart=None,
	no_cache=None,
	filters=None,
	from_date=None,
	to_date=None,
	timespan=None,
	time_interval=None,
	heatmap_year=None,
):
	if chart_name:
		chart = frappe.get_doc("Dashboard Chart", chart_name)
	elif isinstance(chart, str | dict):
		chart = frappe._dict(frappe.parse_json(chart) or {})
	elif not chart:
		chart = frappe._dict()

	filters = frappe.parse_json(filters) or frappe.parse_json(chart.get("filters_json")) or {}
	if not isinstance(filters, dict):
		filters = {}

	company = filters.get("company") or frappe.defaults.get_user_default("Company")
	if not company:
		frappe.throw(_("Company is required."))

	timespan = timespan or chart.get("timespan") or "Last Year"
	time_interval = time_interval or chart.get("time_interval") or "Monthly"
	to_date = getdate(to_date or chart.get("to_date") or nowdate())
	if from_date or chart.get("from_date"):
		from_date = getdate(from_date or chart.get("from_date"))
	else:
		from_date = getdate(get_from_date_from_timespan(to_date, timespan))

	from_date = get_first_day(from_date)
	month_ends = get_dates_from_timegrain(from_date, to_date, time_interval)
	labels = [get_period(month_end, time_interval) for month_end in month_ends]
	month_keys = [get_first_day(month_end).strftime("%Y-%m-%d") for month_end in month_ends]

	accrued = get_accrued_commissions(company, from_date, to_date)
	paid = get_paid_commissions(company, from_date, to_date)

	return {
		"labels": labels,
		"datasets": [
			{
				"name": _("Commission Accrued (SI)"),
				"values": [flt(accrued.get(key)) for key in month_keys],
			},
			{
				"name": _("Commission Paid (SIP)"),
				"values": [flt(paid.get(key)) for key in month_keys],
			},
		],
		"type": "bar",
	}


def get_accrued_commissions(company, from_date, to_date):
	# Include returns so credit notes net against accrued commission.
	rows = frappe.db.sql(
		"""
		select
			date_format(si.posting_date, '%%Y-%%m-01') as month_start,
			sum(st.incentives) as amount
		from `tabSales Invoice` si
		inner join `tabSales Team` st
			on st.parent = si.name
			and st.parenttype = 'Sales Invoice'
		where si.docstatus = 1
			and si.company = %(company)s
			and si.posting_date between %(from_date)s and %(to_date)s
			and ifnull(st.incentives, 0) != 0
		group by month_start
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	return {row.month_start: flt(row.amount) for row in rows}


def get_paid_commissions(company, from_date, to_date):
	rows = frappe.db.sql(
		"""
		select
			date_format(sip.posting_date, '%%Y-%%m-01') as month_start,
			sum(sip.total_incentive_amount) as amount
		from `tabSales Incentive Payout` sip
		where sip.docstatus = 1
			and sip.company = %(company)s
			and sip.posting_date between %(from_date)s and %(to_date)s
		group by month_start
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	return {row.month_start: flt(row.amount) for row in rows}
