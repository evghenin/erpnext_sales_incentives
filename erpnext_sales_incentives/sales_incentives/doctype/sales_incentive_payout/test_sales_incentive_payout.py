# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from erpnext.accounts.doctype.account.test_account import create_account
from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
from erpnext.selling.doctype.sales_order.test_sales_order import make_sales_order
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from erpnext_sales_incentives.sales_incentives.custom_fields import ensure_custom_fields
from erpnext_sales_incentives.sales_incentives.doctype.sales_incentive_payout.sales_incentive_payout import (
	get_available_sales_documents,
	refresh_reference_amounts,
)


class TestSalesIncentivePayout(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_custom_fields()
		cls.company = "_Test Company"
		cls.group_sales_person = "Sales Team"
		employee = make_employee("sales.incentive.payout@example.com", company=cls.company)
		cls.sales_person = "Test Incentive Sales Person"
		if not frappe.db.exists("Sales Person", cls.sales_person):
			frappe.get_doc(
				{
					"doctype": "Sales Person",
					"sales_person_name": cls.sales_person,
					"parent_sales_person": cls.group_sales_person,
					"is_group": 0,
					"enabled": 1,
					"employee": employee,
				}
			).insert()
		cls.expense_account = create_account(
			account_name="_Test Sales Bonus Expense",
			account_type="Expense Account",
			parent_account="Indirect Expenses - _TC",
			company=cls.company,
			account_currency="INR",
		)
		cls.source_account = create_account(
			account_name="_Test Sales Bonus Source",
			account_type="Temporary",
			parent_account="Temporary Accounts - _TC",
			company=cls.company,
			account_currency="INR",
		)
		frappe.db.set_value(
			"Company",
			cls.company,
			{
				"sales_incentive_source_account": cls.source_account,
				"sales_incentive_target_account": cls.expense_account,
			},
		)

	def test_sales_person_group_is_not_allowed(self):
		doc = frappe.new_doc("Sales Incentive Payout")
		doc.company = self.company
		doc.posting_date = frappe.utils.nowdate()
		doc.sales_person = self.group_sales_person

		self.assertRaisesRegex(frappe.ValidationError, "Is Group", doc.insert)

	def test_draft_payout_does_not_reserve_invoice_until_submit(self):
		si = self._make_sales_invoice()

		payout = self._make_payout(self.sales_person, [{"sales_invoice": si.name}])
		payout.insert()

		# Drafts no longer reserve invoices — same SI can appear for another draft.
		available = get_available_sales_documents(
			self.sales_person,
			company=self.company,
		)
		self.assertIn(si.name, {row["sales_invoice"] for row in available})

		other_draft = self._make_payout(self.sales_person, [{"sales_invoice": si.name}])
		other_draft.insert()

		payout.submit()
		available_after_submit = get_available_sales_documents(
			self.sales_person,
			company=self.company,
		)
		self.assertNotIn(si.name, {row["sales_invoice"] for row in available_after_submit})

		self.assertRaisesRegex(frappe.ValidationError, "already linked", other_draft.submit)
		other_draft.reload()
		other_draft.delete()
		payout.cancel()

	def test_available_documents_exclude_zero_incentive_rows(self):
		si = self._make_sales_invoice()
		frappe.db.set_value(
			"Sales Team",
			si.sales_team[0].name,
			{"commission_rate": 0, "incentives": 0},
			update_modified=False,
		)

		available = get_available_sales_documents(self.sales_person, company=self.company)
		self.assertNotIn(si.name, {row["sales_invoice"] for row in available})

	def test_submit_creates_journal_entry_from_company_defaults_and_cancel_cancels_it(self):
		si = self._make_sales_invoice()

		payout = self._make_payout(self.sales_person, [{"sales_invoice": si.name}])
		payout.insert()
		self.assertEqual(payout.source_account, self.source_account)
		self.assertEqual(payout.target_account, self.expense_account)

		payout.submit()

		self.assertTrue(payout.journal_entry)
		je = frappe.get_doc("Journal Entry", payout.journal_entry)
		self.assertEqual(je.docstatus, 1)

		debit_rows = [row for row in je.accounts if row.account == self.expense_account]
		credit_rows = [row for row in je.accounts if row.account == self.source_account]
		self.assertEqual(len(debit_rows), 1)
		self.assertEqual(len(credit_rows), 1)
		self.assertEqual(debit_rows[0].debit_in_account_currency, payout.total_incentive_amount)
		self.assertEqual(credit_rows[0].credit_in_account_currency, payout.total_incentive_amount)
		self.assertFalse(credit_rows[0].party_type)
		self.assertFalse(credit_rows[0].party)

		payout.cancel()
		je.reload()
		self.assertEqual(je.docstatus, 2)
		self.assertFalse(self._get_sales_team_payout(si.name))

	def test_submit_links_sales_team_and_locks_row(self):
		si = self._make_sales_invoice()
		payout = self._make_payout(self.sales_person, [{"sales_invoice": si.name}])
		payout.insert()
		payout.submit()

		self.assertEqual(self._get_sales_team_payout(si.name), payout.name)

		other_sales_person = self._ensure_other_sales_person()
		si.reload()
		si.sales_team[0].sales_person = other_sales_person
		self.assertRaisesRegex(frappe.ValidationError, "cannot be edited", si.save)

		si.reload()
		si.sales_team[0].incentives = flt(si.sales_team[0].incentives) + 1
		self.assertRaisesRegex(frappe.ValidationError, "cannot be edited", si.save)

		si.reload()
		si.set("sales_team", [])
		self.assertRaisesRegex(frappe.ValidationError, "cannot be removed", si.save)

		si.reload()
		self.assertRaisesRegex(frappe.ValidationError, "Cancel the payout first", si.cancel)

		payout.cancel()
		self.assertFalse(self._get_sales_team_payout(si.name))

		si.reload()
		si.cancel()
		self.assertEqual(si.docstatus, 2)

	def test_submit_rejects_stale_amounts_until_refresh(self):
		si = self._make_sales_invoice()
		payout = self._make_payout(self.sales_person, [{"sales_invoice": si.name}])
		payout.insert()
		snapshot_incentive = flt(payout.references[0].incentive_amount)
		stale_incentive = snapshot_incentive * 2

		frappe.db.set_value(
			"Sales Team",
			si.sales_team[0].name,
			{
				"commission_rate": "20",
				"incentives": stale_incentive,
			},
			update_modified=False,
		)

		self.assertRaisesRegex(frappe.ValidationError, "no longer match", payout.submit)

		refresh_reference_amounts(payout.name)
		payout.reload()
		self.assertEqual(flt(payout.references[0].incentive_amount), stale_incentive)
		payout.submit()
		self.assertEqual(self._get_sales_team_payout(si.name), payout.name)
		payout.cancel()

	def _make_payout(self, sales_person, references):
		doc = frappe.new_doc("Sales Incentive Payout")
		doc.company = self.company
		doc.posting_date = frappe.utils.nowdate()
		doc.sales_person = sales_person
		for row in references:
			doc.append("references", row)
		return doc

	def _get_sales_team_payout(self, sales_invoice):
		return frappe.db.get_value(
			"Sales Team",
			{
				"parenttype": "Sales Invoice",
				"parent": sales_invoice,
				"sales_person": self.sales_person,
			},
			"sales_incentive_payout",
		)

	def _ensure_other_sales_person(self):
		name = "Test Incentive Sales Person Other"
		if not frappe.db.exists("Sales Person", name):
			frappe.get_doc(
				{
					"doctype": "Sales Person",
					"sales_person_name": name,
					"parent_sales_person": self.group_sales_person,
					"is_group": 0,
					"enabled": 1,
				}
			).insert()
		return name

	def _make_sales_invoice(self):
		so = make_sales_order(
			company=self.company,
			do_not_submit=True,
			customer="_Test Customer",
			item_code="INV00001",
			warehouse="Stores - _TC",
			qty=1,
			rate=100,
		)
		so.set("sales_team", [])
		so.save()
		so.submit()

		si = make_sales_invoice(so.name)
		si.set("sales_team", [])
		si.append(
			"sales_team",
			{
				"sales_person": self.sales_person,
				"allocated_percentage": 100,
				"commission_rate": 10,
			},
		)
		si.insert()
		si.submit()
		return si
