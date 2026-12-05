# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate


class SalesIncentivePayout(Document):
	def validate(self):
		self.set_defaults()
		self.validate_sales_person()
		self.validate_accounts()
		self._reference_cache = {}
		self.sync_reference_rows()
		self.validate_reference_rows()
		self.set_total_amount()

	def on_submit(self):
		self.link_sales_team_rows()
		self.create_journal_entry()

	def on_cancel(self):
		self.unlink_sales_team_rows()
		self.cancel_journal_entry()
		self.clear_payment_entry_link()

	def set_defaults(self):
		if not self.company:
			self.company = get_default_company()
		if not self.posting_date:
			self.posting_date = nowdate()
		self.set_accounts_from_company()
		self.set_employee_from_sales_person()

	def set_accounts_from_company(self):
		if not self.company:
			return

		defaults = frappe.db.get_value(
			"Company",
			self.company,
			["sales_incentive_source_account", "sales_incentive_target_account"],
			as_dict=True,
		)
		if not defaults:
			return

		if not self.source_account and defaults.sales_incentive_source_account:
			self.source_account = defaults.sales_incentive_source_account
		if not self.target_account and defaults.sales_incentive_target_account:
			self.target_account = defaults.sales_incentive_target_account

	def validate_sales_person(self):
		if not self.sales_person:
			frappe.throw(_("Sales Person is required."))

		sales_person = frappe.db.get_value(
			"Sales Person", self.sales_person, ["is_group", "enabled", "employee"], as_dict=True
		)
		if not sales_person:
			frappe.throw(_("Sales Person {0} does not exist.").format(self.sales_person))
		if sales_person.is_group:
			frappe.throw(
				_("Sales Incentive Payout is allowed only for a Sales Person with Is Group unchecked.")
			)
		if not sales_person.enabled:
			frappe.throw(_("Sales Person {0} is disabled.").format(self.sales_person))

		self.set_employee_from_sales_person(sales_person.employee)

	def set_employee_from_sales_person(self, employee=None):
		if employee is None:
			employee = frappe.db.get_value("Sales Person", self.sales_person, "employee")
		if employee and frappe.db.exists("Employee", employee):
			self.employee = employee
		else:
			self.employee = None

	def validate_accounts(self):
		if not self.company:
			frappe.throw(_("Company is required."))

		for label, account, expected_root_type in (
			(_("Source Account"), self.source_account, "Asset"),
			(_("Target Account"), self.target_account, "Expense"),
		):
			if not account:
				frappe.throw(
					_(
						"{0} is required. Set it on the payout or configure Sales Incentive Defaults on Company."
					).format(label)
				)

			account_details = frappe.db.get_value(
				"Account", account, ["company", "is_group", "root_type"], as_dict=True
			)
			if not account_details:
				frappe.throw(_("{0} {1} does not exist.").format(label, account))
			if account_details.company and account_details.company != self.company:
				frappe.throw(
					_("{0} {1} belongs to company {2}, but payout company is {3}.").format(
						label, account, account_details.company, self.company
					)
				)
			if account_details.is_group:
				frappe.throw(_("{0} {1} cannot be a group account.").format(label, account))
			if account_details.root_type != expected_root_type:
				frappe.throw(_("{0} {1} must be a {2} account.").format(label, account, expected_root_type))

	def get_cached_reference_details(self, sales_invoice):
		cache = getattr(self, "_reference_cache", None)
		if cache is None:
			self._reference_cache = {}
			cache = self._reference_cache
		if sales_invoice not in cache:
			cache[sales_invoice] = get_reference_details(
				sales_invoice, self.sales_person, company=self.company
			)
		return cache[sales_invoice]

	def sync_reference_rows(self):
		for row in self.references or []:
			if not row.sales_invoice:
				continue

			reference = self.get_cached_reference_details(row.sales_invoice)
			row.posting_date = reference.posting_date
			row.customer = reference.customer
			row.currency = reference.currency
			# Seed snapshot once for API/manual rows; never overwrite an existing snapshot.
			if not (
				flt(row.allocated_percentage)
				or flt(row.commission_rate)
				or flt(row.commission_base_amount)
				or flt(row.incentive_amount)
			):
				self.apply_reference_amounts(row, reference)

	def apply_reference_amounts(self, reference_row, reference):
		reference_row.posting_date = reference.posting_date
		reference_row.customer = reference.customer
		reference_row.currency = reference.currency
		reference_row.allocated_percentage = reference.allocated_percentage
		reference_row.commission_rate = reference.commission_rate
		reference_row.commission_base_amount = reference.allocated_amount
		reference_row.incentive_amount = reference.incentives

	def refresh_reference_amounts(self):
		if self.docstatus != 0:
			frappe.throw(_("Refresh Amounts is only allowed for draft payouts."))
		if not self.references:
			frappe.throw(_("Add at least one Sales Invoice."))

		self._reference_cache = {}
		for row in self.references:
			if not row.sales_invoice:
				continue
			reference = self.get_cached_reference_details(row.sales_invoice)
			self.apply_reference_amounts(row, reference)

		self.set_total_amount()

	def validate_reference_rows(self):
		if not self.references:
			frappe.throw(_("Add at least one Sales Invoice."))

		# Only submitted payouts claim invoices; drafts do not reserve them.
		existing_claims = get_claimed_invoices(self.sales_person, exclude_payout=self.name)
		current_invoices: set[str] = set()

		for row in self.references:
			if not row.sales_invoice:
				frappe.throw(_("Row {0}: Sales Invoice is required.").format(row.idx))

			reference = self.get_cached_reference_details(row.sales_invoice)
			if flt(reference.incentives) <= 0:
				frappe.throw(
					_("Row {0}: Sales Invoice {1} has no incentive amount for Sales Person {2}.").format(
						row.idx, row.sales_invoice, self.sales_person
					)
				)

			self.validate_reference_amounts(row, reference)
			self.validate_sales_invoice_reference(row, row.sales_invoice, existing_claims, current_invoices)
			current_invoices.add(row.sales_invoice)

	def validate_reference_amounts(self, row, reference):
		comparisons = (
			(_("Contribution %"), row.allocated_percentage, reference.allocated_percentage),
			(_("Commission Rate"), row.commission_rate, reference.commission_rate),
			(_("Commission Base Amount"), row.commission_base_amount, reference.allocated_amount),
			(_("Incentive Amount"), row.incentive_amount, reference.incentives),
		)
		mismatches = []
		for label, snapshot, live in comparisons:
			if flt(snapshot) != flt(live):
				mismatches.append(_("{0}: expected {1}, found {2}").format(label, flt(snapshot), flt(live)))

		if mismatches:
			frappe.throw(
				_(
					"Row {0}: amounts on Sales Invoice {1} no longer match this payout. "
					"Use Refresh Amounts or fix the reference document. {2}"
				).format(row.idx, row.sales_invoice, "; ".join(mismatches))
			)

	def validate_sales_invoice_reference(self, row, sales_invoice, claimed_invoices, current_invoices):
		if sales_invoice in claimed_invoices or sales_invoice in current_invoices:
			frappe.throw(
				_(
					"Row {0}: Sales Invoice {1} is already linked to another payout for Sales Person {2}."
				).format(row.idx, sales_invoice, self.sales_person)
			)

	def set_total_amount(self):
		self.total_incentive_amount = sum(flt(row.incentive_amount) for row in self.references or [])
		if self.total_incentive_amount <= 0:
			frappe.throw(_("Total Incentive Amount must be greater than zero."))

	def create_journal_entry(self):
		if self.journal_entry:
			frappe.throw(_("Journal Entry {0} is already linked to this payout.").format(self.journal_entry))

		je = frappe.new_doc("Journal Entry")
		je.voucher_type = "Journal Entry"
		je.posting_date = self.posting_date
		je.company = self.company
		je.user_remark = _("Sales incentive payout {0} for {1}").format(self.name, self.sales_person)

		je.append(
			"accounts",
			build_journal_entry_account(
				self,
				self.target_account,
				debit=self.total_incentive_amount,
			),
		)
		je.append(
			"accounts",
			build_journal_entry_account(
				self,
				self.source_account,
				credit=self.total_incentive_amount,
			),
		)

		je.flags.ignore_permissions = True
		je.submit()
		self.db_set("journal_entry", je.name)

	def cancel_journal_entry(self):
		if not self.journal_entry:
			return

		je = frappe.get_doc("Journal Entry", self.journal_entry)
		if je.docstatus == 1:
			je.flags.ignore_permissions = True
			je.cancel()

	def clear_payment_entry_link(self):
		if self.payment_entry:
			self.db_set("payment_entry", None)

	def link_sales_team_rows(self):
		for row in self.references or []:
			sales_team_row = get_sales_team_row(row.sales_invoice, self.sales_person)
			# Atomic claim: only succeeds when the row is still unlinked.
			frappe.db.sql(
				"""
				update `tabSales Team`
				set sales_incentive_payout = %s
				where name = %s
					and ifnull(sales_incentive_payout, '') = ''
				""",
				(self.name, sales_team_row.name),
			)
			linked = frappe.db.get_value("Sales Team", sales_team_row.name, "sales_incentive_payout")
			if linked != self.name:
				frappe.throw(
					_(
						"Row {0}: Sales Invoice {1} for Sales Person {2} is already linked to Sales Incentive Payout {3}."
					).format(row.idx, row.sales_invoice, self.sales_person, linked or _("another payout"))
				)

	def unlink_sales_team_rows(self):
		frappe.db.sql(
			"""
			update `tabSales Team`
			set sales_incentive_payout = null
			where sales_incentive_payout = %s
			""",
			self.name,
		)


def get_default_company():
	company = frappe.defaults.get_user_default("Company")
	if company:
		return company

	companies = frappe.get_all("Company", pluck="name", limit=2)
	if len(companies) == 1:
		return companies[0]
	return None


def get_reference_details(sales_invoice, sales_person, company=None):
	return_row = frappe.db.sql(
		"""
		select
			dt.name,
			dt.posting_date,
			dt.customer,
			dt.currency,
			st.name as sales_team_row,
			st.allocated_percentage,
			st.commission_rate,
			st.allocated_amount,
			st.incentives
		from `tabSales Invoice` dt
		inner join `tabSales Team` st
			on st.parent = dt.name
			and st.parenttype = 'Sales Invoice'
		where dt.name = %(sales_invoice)s
			and dt.docstatus = 1
			and ifnull(dt.is_return, 0) = 0
			and st.sales_person = %(sales_person)s
			and (%(company)s is null or dt.company = %(company)s)
		""",
		{
			"sales_invoice": sales_invoice,
			"sales_person": sales_person,
			"company": company,
		},
		as_dict=True,
	)

	if not return_row:
		frappe.throw(
			_(
				"Sales Invoice {0} is not submitted, is a return, belongs to another company, "
				"or does not include Sales Person {1}."
			).format(sales_invoice, sales_person)
		)
	if len(return_row) > 1:
		frappe.throw(
			_("Sales Invoice {0} has more than one Sales Team row for Sales Person {1}.").format(
				sales_invoice, sales_person
			)
		)

	return frappe._dict(return_row[0])


def get_sales_team_row(sales_invoice, sales_person):
	rows = frappe.get_all(
		"Sales Team",
		filters={
			"parenttype": "Sales Invoice",
			"parent": sales_invoice,
			"sales_person": sales_person,
		},
		fields=["name", "sales_incentive_payout"],
	)
	if not rows:
		frappe.throw(
			_("Sales Invoice {0} does not include Sales Person {1}.").format(sales_invoice, sales_person)
		)
	if len(rows) > 1:
		frappe.throw(
			_("Sales Invoice {0} has more than one Sales Team row for Sales Person {1}.").format(
				sales_invoice, sales_person
			)
		)
	return rows[0]


def build_journal_entry_account(doc, account, debit=0, credit=0):
	account_type = frappe.get_cached_value("Account", account, "account_type")
	entry = {"account": account}
	if debit:
		entry["debit_in_account_currency"] = debit
	if credit:
		entry["credit_in_account_currency"] = credit

	if account_type in ("Receivable", "Payable"):
		if account_type != "Payable":
			frappe.throw(
				_(
					"Account {0} is Receivable. Only Payable accounts are supported for Employee party booking."
				).format(account)
			)
		if not doc.employee:
			frappe.throw(
				_(
					"Sales Person {0} must be linked to an Employee because account {1} requires party details."
				).format(doc.sales_person, account)
			)
		entry.update({"party_type": "Employee", "party": doc.employee})

	return entry


def get_claimed_invoices(sales_person, exclude_payout=None):
	"""Invoices claimed by submitted payouts only (drafts do not reserve)."""
	rows = frappe.db.sql(
		"""
		select child.sales_invoice
		from `tabSales Incentive Payout Reference` child
		inner join `tabSales Incentive Payout` parent on parent.name = child.parent
		where parent.sales_person = %(sales_person)s
			and parent.docstatus = 1
			and (%(exclude_payout)s = '' or parent.name != %(exclude_payout)s)
		""",
		{"sales_person": sales_person, "exclude_payout": exclude_payout or ""},
		as_dict=True,
	)
	return {row.sales_invoice for row in rows if row.sales_invoice}


def query_sales_invoices(sales_person, company=None, from_date=None, to_date=None):
	return frappe.db.sql(
		"""
		select
			dt.name as sales_invoice,
			dt.posting_date,
			dt.customer,
			dt.currency,
			st.allocated_percentage,
			st.commission_rate,
			st.allocated_amount as commission_base_amount,
			st.incentives as incentive_amount
		from `tabSales Invoice` dt
		inner join `tabSales Team` st
			on st.parent = dt.name
			and st.parenttype = 'Sales Invoice'
		where dt.docstatus = 1
			and ifnull(dt.is_return, 0) = 0
			and st.sales_person = %(sales_person)s
			and ifnull(st.incentives, 0) > 0
			and ifnull(st.sales_incentive_payout, '') = ''
			and (%(company)s is null or dt.company = %(company)s)
			and (%(from_date)s is null or dt.posting_date >= %(from_date)s)
			and (%(to_date)s is null or dt.posting_date <= %(to_date)s)
		order by dt.posting_date desc, dt.name desc
		""",
		{
			"sales_person": sales_person,
			"company": company,
			"from_date": getdate(from_date) if from_date else None,
			"to_date": getdate(to_date) if to_date else None,
		},
		as_dict=True,
	)


@frappe.whitelist()
def refresh_reference_amounts(payout):
	doc = frappe.get_doc("Sales Incentive Payout", payout)
	doc.check_permission("write")
	doc.refresh_reference_amounts()
	doc.save()
	return doc.as_dict()


@frappe.whitelist()
def get_available_sales_documents(sales_person, from_date=None, to_date=None, company=None, payout=None):
	if not sales_person:
		frappe.throw(_("Select a Sales Person first."))

	payout_exists = bool(payout and frappe.db.exists("Sales Incentive Payout", payout))
	current_doc = None
	if payout_exists:
		current_doc = frappe.get_doc("Sales Incentive Payout", payout)
		current_doc.check_permission("write")
	else:
		frappe.has_permission("Sales Incentive Payout", "create", throw=True)
		payout = None

	sales_person_doc = frappe.db.get_value(
		"Sales Person", sales_person, ["is_group", "enabled"], as_dict=True
	)
	if not sales_person_doc or sales_person_doc.is_group or not sales_person_doc.enabled:
		frappe.throw(_("Select an enabled Sales Person with Is Group unchecked."))

	rows = query_sales_invoices(sales_person, company=company, from_date=from_date, to_date=to_date)
	claimed = get_claimed_invoices(sales_person, exclude_payout=payout)
	current_claims = set()

	if current_doc:
		for row in current_doc.references or []:
			if row.sales_invoice:
				current_claims.add(row.sales_invoice)

	available = []
	for row in rows:
		if row.sales_invoice in current_claims or row.sales_invoice in claimed:
			continue
		available.append(row)

	return available


@frappe.whitelist()
def create_payment_entry(payout, paid_from=None, reference_no=None, reference_date=None):
	"""Create a Payment Entry that clears the Employee Payable booked by the payout JE."""
	doc = frappe.get_doc("Sales Incentive Payout", payout)
	doc.check_permission("write")

	if doc.docstatus != 1:
		frappe.throw(_("Payment Entry can only be created for a submitted payout."))
	if doc.payment_entry:
		frappe.throw(_("Payment Entry {0} is already linked to this payout.").format(doc.payment_entry))
	if not doc.employee:
		frappe.throw(_("Sales Person {0} must be linked to an Employee.").format(doc.sales_person))
	if not doc.journal_entry:
		frappe.throw(_("Journal Entry is required before creating a Payment Entry."))

	source_account_type = frappe.get_cached_value("Account", doc.source_account, "account_type")
	if source_account_type != "Payable":
		frappe.throw(
			_(
				"Create Payment Entry is only available when Source Account is a Payable account "
				"(Employee liability). Current Source Account type is {0}."
			).format(source_account_type or _("blank"))
		)

	if not paid_from:
		paid_from = frappe.get_cached_value(
			"Company", doc.company, "default_cash_account"
		) or frappe.get_cached_value("Company", doc.company, "default_bank_account")
	if not paid_from:
		frappe.throw(_("Set Paid From (Bank/Cash account) or configure Company default cash/bank account."))

	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = "Pay"
	pe.company = doc.company
	pe.posting_date = doc.posting_date
	pe.party_type = "Employee"
	pe.party = doc.employee
	pe.paid_from = paid_from
	pe.paid_to = doc.source_account
	pe.paid_amount = doc.total_incentive_amount
	pe.received_amount = doc.total_incentive_amount
	pe.reference_no = reference_no
	pe.reference_date = reference_date or doc.posting_date
	pe.remarks = _("Payment against Sales Incentive Payout {0}").format(doc.name)

	pe.append(
		"references",
		{
			"reference_doctype": "Journal Entry",
			"reference_name": doc.journal_entry,
			"total_amount": doc.total_incentive_amount,
			"outstanding_amount": doc.total_incentive_amount,
			"allocated_amount": doc.total_incentive_amount,
		},
	)

	pe.insert()
	doc.db_set("payment_entry", pe.name)
	return pe.name
