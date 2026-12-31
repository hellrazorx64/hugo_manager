app_name = "hugo_manager"
app_title = "Hugo Manager"
app_publisher = "Hugo Manager"
app_description = "Manage Hugo folders, publications, previews, and static builds from Frappe GUI"
app_email = "info@hugomanager.local"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "hugo_manager",
# 		"logo": "/assets/hugo_manager/logo.png",
# 		"title": "Hugo Manager",
# 		"route": "/hugo_manager",
# 		"has_permission": "hugo_manager.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/hugo_manager/css/hugo_manager.css"
# app_include_js = "/assets/hugo_manager/js/hugo_manager.js"

# include js, css files in header of web template
# web_include_css = "/assets/hugo_manager/css/hugo_manager.css"
# web_include_js = "/assets/hugo_manager/js/hugo_manager.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "hugo_manager/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {"Event": "public/js/event_booking.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "hugo_manager/public/icons.svg"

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

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "hugo_manager.utils.jinja_methods",
# 	"filters": "hugo_manager.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "hugo_manager.install.before_install"
# after_install = "hugo_manager.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "hugo_manager.uninstall.before_uninstall"
# after_uninstall = "hugo_manager.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "hugo_manager.utils.before_app_install"
# after_app_install = "hugo_manager.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "hugo_manager.utils.before_app_uninstall"
# after_app_uninstall = "hugo_manager.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "hugo_manager.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "hugo_manager.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["hugo_manager.search.awesomebar_results"]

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

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

scheduler_events = {
	"cron": {
		"*/5 * * * *": [
			"hugo_manager.hugo_manager.doctype.cloud_container.cloud_container.sync_all_active_containers"
		]
	}
}

# Testing
# -------

# before_tests = "hugo_manager.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "hugo_manager.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "hugo_manager.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "hugo_manager.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["hugo_manager.utils.before_request"]
# after_request = ["hugo_manager.utils.after_request"]

# Job Events
# ----------
# before_job = ["hugo_manager.utils.before_job"]
# after_job = ["hugo_manager.utils.after_job"]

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
# 	"hugo_manager.auth.validate"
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


page_renderer = [
	"hugo_manager.hugo_manager.preview_renderer.HugoPreviewRenderer"
]

scheduler_events = {
	"cron": {
		"*/5 * * * *": [
			"hugo_manager.hugo_manager.scheduler.publish_scheduled_posts"
		]
	}
}
