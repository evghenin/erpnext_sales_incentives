# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from erpnext.selling.doctype.sales_order.test_sales_order import make_sales_order
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase
from frappe.utils import cint

from erpnext_sales_incentives.sales_incentives.custom_fields import ensure_custom_fields
from erpnext_sales_incentives.sales_incentives.sales_team import (
	apply_customer_type_rates,
	apply_sales_incentives,
	assign_own_sales_person,
	get_auto_assign_sales_person,
	get_commission_rate,
	prevent_return_against_paid_incentive,
	validate_sales_person,
)


class TestSalesTeamIncentives(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_custom_fields()
		cls.company = "_Test Company"
		cls.group_sales_person = "Sales Team"
		cls.user = "sales.incentive.team@example.com"
		cls.employee = make_employee(cls.user, company=cls.company)
		cls.sales_person = "Test Incentive Team Sales Person"
		if not frappe.db.exists("Sales Person", cls.sales_person):
			frappe.get_doc(
				{
					"doctype": "Sales Person",
					"sales_person_name": cls.sales_person,
					"parent_sales_person": cls.group_sales_person,
					"is_group": 0,
					"enabled": 1,
					"employee": cls.employee,
					"commission_rate": 5,
					"auto_assign_own_transactions": 1,
					"commission_by_customer_type": [
						{"customer_type": "Company", "commission_rate": 12},
					],
				}
			).insert()
		else:
			doc = frappe.get_doc("Sales Person", cls.sales_person)
			doc.auto_assign_own_transactions = 1
			doc.employee = cls.employee
			doc.commission_rate = 5
			doc.set(
				"commission_by_customer_type",
				[{"customer_type": "Company", "commission_rate": 12}],
			)
			doc.save()

	def test_root_sales_person_can_save_incentive_fields(self):
		doc = frappe.get_doc("Sales Person", self.group_sales_person)
		doc.auto_assign_own_transactions = 0
		doc.set(
			"commission_by_customer_type",
			[
				{"customer_type": "Company", "commission_rate": 3.6},
				{"customer_type": "Individual", "commission_rate": 6},
			],
		)
		# Mimic ERPNext validate assigning parent=root on an empty parent.
		doc.parent_sales_person = self.group_sales_person
		validate_sales_person(doc)
		self.assertFalse(doc.parent_sales_person)
		doc.save()
		doc.reload()
		self.assertEqual(len(doc.commission_by_customer_type), 2)
		self.assertEqual(doc.auto_assign_own_transactions, 0)

	def test_validate_sales_person_rejects_duplicate_customer_type(self):
		doc = frappe.get_doc("Sales Person", self.sales_person)
		doc.append("commission_by_customer_type", {"customer_type": "Company", "commission_rate": 8})
		self.assertRaisesRegex(frappe.ValidationError, "already used", validate_sales_person, doc)

	def test_validate_sales_person_rejects_rate_out_of_range(self):
		doc = frappe.get_doc("Sales Person", self.sales_person)
		doc.set(
			"commission_by_customer_type",
			[{"customer_type": "Individual", "commission_rate": 150}],
		)
		self.assertRaisesRegex(frappe.ValidationError, "between 0 and 100", validate_sales_person, doc)

	def test_get_auto_assign_sales_person_for_user(self):
		frappe.set_user(self.user)
		try:
			match = get_auto_assign_sales_person()
			self.assertEqual(match.name, self.sales_person)
		finally:
			frappe.set_user("Administrator")

	def test_assign_own_sales_person_fills_empty_team(self):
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
		frappe.set_user(self.user)
		try:
			assign_own_sales_person(so)
			self.assertEqual(len(so.sales_team), 1)
			self.assertEqual(so.sales_team[0].sales_person, self.sales_person)
			self.assertEqual(so.sales_team[0].allocated_percentage, 100)
		finally:
			frappe.set_user("Administrator")

	def test_apply_customer_type_rates_overrides_default(self):
		frappe.db.set_value("Customer", "_Test Customer", "customer_type", "Company")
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
		so.append(
			"sales_team",
			{
				"sales_person": self.sales_person,
				"allocated_percentage": 100,
				"commission_rate": 5,
			},
		)
		apply_customer_type_rates(so)
		self.assertEqual(float(so.sales_team[0].commission_rate), 12)

	def test_commission_rate_inherits_from_parent_group(self):
		parent_name = "Test Incentive Parent Group"
		child_name = "Test Incentive Child No Rate"
		if not frappe.db.exists("Sales Person", parent_name):
			frappe.get_doc(
				{
					"doctype": "Sales Person",
					"sales_person_name": parent_name,
					"parent_sales_person": self.group_sales_person,
					"is_group": 1,
					"enabled": 1,
					"commission_rate": 18,
					"commission_by_customer_type": [
						{"customer_type": "Company", "commission_rate": 22},
					],
				}
			).insert()
		else:
			parent = frappe.get_doc("Sales Person", parent_name)
			parent.is_group = 1
			parent.commission_rate = 18
			parent.set(
				"commission_by_customer_type",
				[{"customer_type": "Company", "commission_rate": 22}],
			)
			parent.save()

		if not frappe.db.exists("Sales Person", child_name):
			frappe.get_doc(
				{
					"doctype": "Sales Person",
					"sales_person_name": child_name,
					"parent_sales_person": parent_name,
					"is_group": 0,
					"enabled": 1,
					"commission_rate": "",
				}
			).insert()
		else:
			child = frappe.get_doc("Sales Person", child_name)
			child.parent_sales_person = parent_name
			child.commission_rate = ""
			child.set("commission_by_customer_type", [])
			child.save()

		frappe.db.set_value("Customer", "_Test Customer", "customer_type", "Company")
		self.assertEqual(float(get_commission_rate(child_name, "_Test Customer")), 22)

		frappe.db.set_value("Customer", "_Test Customer", "customer_type", "Individual")
		self.assertEqual(float(get_commission_rate(child_name, "_Test Customer")), 18)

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
		so.append(
			"sales_team",
			{
				"sales_person": child_name,
				"allocated_percentage": 100,
				"commission_rate": "",
			},
		)
		apply_customer_type_rates(so)
		self.assertEqual(float(so.sales_team[0].commission_rate), 18)

	def test_apply_sales_incentives_sets_rate_after_submit(self):
		frappe.db.set_value("Customer", "_Test Customer", "customer_type", "Company")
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
		so.append(
			"sales_team",
			{
				"sales_person": self.sales_person,
				"allocated_percentage": 100,
				"commission_rate": 5,
				"allocated_amount": 100,
			},
		)
		so.save()
		so.submit()

		so.sales_team[0].commission_rate = 0
		so.sales_team[0].incentives = 0
		apply_sales_incentives(so)

		self.assertEqual(float(so.sales_team[0].commission_rate), 12)
		self.assertEqual(float(so.sales_team[0].incentives), 12)

	def test_sales_invoice_override_works_without_pos_next(self):
		from unittest.mock import patch

		from erpnext.accounts.doctype.sales_invoice.sales_invoice import (
			SalesInvoice as ERPNextSalesInvoice,
		)

		from erpnext_sales_incentives.overrides import sales_invoice as override

		with patch.object(
			override.frappe,
			"get_installed_apps",
			return_value=["frappe", "erpnext", "erpnext_sales_incentives"],
		):
			self.assertIs(override.get_sales_invoice_base(), ERPNextSalesInvoice)

	def test_sales_invoice_override_keeps_pos_next_when_installed(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import (
			SalesInvoice as ERPNextSalesInvoice,
		)
		from frappe.model.base_document import get_controller

		controller = get_controller("Sales Invoice")
		self.assertTrue(issubclass(controller, ERPNextSalesInvoice))
		if "pos_next" in frappe.get_installed_apps():
			from pos_next.overrides.sales_invoice import CustomSalesInvoice

			self.assertTrue(issubclass(controller, CustomSalesInvoice))

	def test_pos_invoice_uses_customer_type_rate_when_building_sales_team(self):
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
		from frappe.utils import flt

		frappe.db.set_value("Customer", "_Test Customer", "customer_type", "Company")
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
		so.append(
			"sales_team",
			{
				"sales_person": self.sales_person,
				"allocated_percentage": 100,
				"commission_rate": 5,
			},
		)
		so.save()
		so.submit()

		si = make_sales_invoice(so.name)
		si.set("sales_team", [])
		si.append(
			"sales_team",
			{
				"sales_person": self.sales_person,
				"allocated_percentage": 100,
				"commission_rate": 0,
			},
		)
		# POS Next rebuilds sales_team from these flags during calculate_contribution.
		si.flags.pos_invoice_level_sales_team = [
			{"sales_person": self.sales_person, "allocated_percentage": 100}
		]
		si.flags.pos_commission_breakdown = {
			"allocated_by_sp": {},
			"incentives_by_sp": {},
			"eligible_total": 0,
		}
		si.insert()
		si.reload()

		self.assertEqual(float(si.sales_team[0].commission_rate), 12)
		self.assertEqual(flt(si.sales_team[0].incentives), 12)

	def test_commission_rate_allow_on_submit_keeps_read_only(self):
		df = frappe.get_meta("Sales Team").get_field("commission_rate")
		self.assertEqual(cint(df.allow_on_submit), 1)
		self.assertEqual(cint(df.read_only), 1)

	def test_return_against_paid_incentive_is_blocked(self):
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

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

		frappe.db.set_value(
			"Sales Team",
			si.sales_team[0].name,
			"sales_incentive_payout",
			"SIP-TEST-LOCK",
			update_modified=False,
		)

		ret = frappe.copy_doc(si)
		ret.is_return = 1
		ret.return_against = si.name
		for item in ret.items:
			item.qty = -abs(item.qty)

		self.assertRaisesRegex(
			frappe.ValidationError,
			"Cancel the payout first",
			prevent_return_against_paid_incentive,
			ret,
		)

		frappe.db.set_value(
			"Sales Team",
			si.sales_team[0].name,
			"sales_incentive_payout",
			None,
			update_modified=False,
		)
