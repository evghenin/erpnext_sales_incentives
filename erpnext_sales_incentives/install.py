# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from erpnext_sales_incentives.sales_incentives.custom_fields import ensure_custom_fields
from erpnext_sales_incentives.sales_incentives.utils import sync_customer_type_options


def after_install():
	ensure_custom_fields()
	sync_customer_type_options()


def after_migrate():
	ensure_custom_fields()
	sync_customer_type_options()


def before_tests():
	ensure_custom_fields()
	sync_customer_type_options()
