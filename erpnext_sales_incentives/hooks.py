app_name = "erpnext_sales_incentives"
app_title = "Sales Incentives"
app_publisher = "Evgheni Nemerenco"
app_description = "Extends sales incentives for the sales team"
app_email = "evgheni.nemerenco@gmail.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "erpnext_sales_incentives",
# 		"logo": "/assets/erpnext_sales_incentives/logo.png",
# 		"title": "Sales Incentives",
# 		"route": "/erpnext_sales_incentives",
# 		"has_permission": "erpnext_sales_incentives.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/erpnext_sales_incentives/css/erpnext_sales_incentives.css"
# app_include_js = "/assets/erpnext_sales_incentives/js/erpnext_sales_incentives.js"

# include js, css files in header of web template
# web_include_css = "/assets/erpnext_sales_incentives/css/erpnext_sales_incentives.css"
# web_include_js = "/assets/erpnext_sales_incentives/js/erpnext_sales_incentives.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "erpnext_sales_incentives/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Sales Order": "public/js/sales_team.js",
	"Sales Invoice": "public/js/sales_team.js",
	"Company": "public/js/company.js",
	"Sales Person": "public/js/sales_person.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "erpnext_sales_incentives/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "erpnext_sales_incentives.utils.jinja_methods",
# 	"filters": "erpnext_sales_incentives.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "erpnext_sales_incentives.install.before_install"
after_install = "erpnext_sales_incentives.install.after_install"
after_migrate = "erpnext_sales_incentives.install.after_migrate"

# Uninstallation
# ------------

before_uninstall = "erpnext_sales_incentives.uninstall.before_uninstall"
# after_uninstall = "erpnext_sales_incentives.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "erpnext_sales_incentives.utils.before_app_install"
# after_app_install = "erpnext_sales_incentives.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "erpnext_sales_incentives.utils.before_app_uninstall"
# after_app_uninstall = "erpnext_sales_incentives.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "erpnext_sales_incentives.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Sales Invoice": "erpnext_sales_incentives.overrides.sales_invoice.SalesInvoice",
}

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Sales Order": {
		"before_validate": "erpnext_sales_incentives.sales_incentives.sales_team.apply_sales_incentives",
		"validate": "erpnext_sales_incentives.sales_incentives.sales_team.validate_locked_sales_team",
		"before_update_after_submit": [
			"erpnext_sales_incentives.sales_incentives.sales_team.apply_sales_incentives",
			"erpnext_sales_incentives.sales_incentives.sales_team.validate_locked_sales_team",
		],
		"before_cancel": "erpnext_sales_incentives.sales_incentives.sales_team.prevent_cancel_with_sales_incentive_payout",
	},
	"Sales Invoice": {
		"before_validate": "erpnext_sales_incentives.sales_incentives.sales_team.apply_sales_incentives",
		"validate": [
			"erpnext_sales_incentives.sales_incentives.sales_team.validate_locked_sales_team",
			"erpnext_sales_incentives.sales_incentives.sales_team.prevent_return_against_paid_incentive",
		],
		"before_update_after_submit": [
			"erpnext_sales_incentives.sales_incentives.sales_team.apply_sales_incentives",
			"erpnext_sales_incentives.sales_incentives.sales_team.validate_locked_sales_team",
		],
		"before_cancel": "erpnext_sales_incentives.sales_incentives.sales_team.prevent_cancel_with_sales_incentive_payout",
	},
	"Sales Person": {
		"validate": "erpnext_sales_incentives.sales_incentives.sales_team.validate_sales_person",
	},
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"erpnext_sales_incentives.tasks.all"
# 	],
# 	"daily": [
# 		"erpnext_sales_incentives.tasks.daily"
# 	],
# 	"hourly": [
# 		"erpnext_sales_incentives.tasks.hourly"
# 	],
# 	"weekly": [
# 		"erpnext_sales_incentives.tasks.weekly"
# 	],
# 	"monthly": [
# 		"erpnext_sales_incentives.tasks.monthly"
# 	],
# }

# Testing
# -------

before_tests = "erpnext_sales_incentives.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "erpnext_sales_incentives.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "erpnext_sales_incentives.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["erpnext_sales_incentives.utils.before_request"]
# after_request = ["erpnext_sales_incentives.utils.after_request"]

# Job Events
# ----------
# before_job = ["erpnext_sales_incentives.utils.before_job"]
# after_job = ["erpnext_sales_incentives.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"erpnext_sales_incentives.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
