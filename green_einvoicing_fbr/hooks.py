app_name = "green_einvoicing_fbr"
app_title = "Green E-Invoicing FBR"
app_publisher = "Green Digitize"
app_description = "FBR (PRAL) Digital Invoicing for ERPNext v15 / v16 - minimal and native"
app_email = "greendigitize@gmail.com"
app_license = "MIT"
required_apps = ["erpnext"]

app_include_css = "green_fbr.bundle.css"

doctype_list_js = {
	"Sales Invoice": "public/js/fbr_list.js",
	"POS Invoice": "public/js/fbr_list.js",
}

doctype_js = {
	"Company": "public/js/company.js",
	"Sales Invoice": "public/js/fbr_invoice.js",
	"POS Invoice": "public/js/fbr_invoice.js",
	"Supplier": "public/js/fbr_party.js",
	"Customer": "public/js/fbr_party.js",
	"Item": "public/js/fbr_party.js",
}

after_install = "green_einvoicing_fbr.setup.install.after_install"
after_migrate = "green_einvoicing_fbr.setup.install.after_migrate"
before_uninstall = "green_einvoicing_fbr.setup.install.before_uninstall"

_inv_events = {
	"before_submit": "green_einvoicing_fbr.fbr.submit.before_submit",
	"on_submit": "green_einvoicing_fbr.fbr.submit.on_submit",
	"before_cancel": "green_einvoicing_fbr.fbr.submit.before_cancel",
}

doc_events = {
	"Company": {
		"validate": "green_einvoicing_fbr.fbr.sync.sync_party",
		"on_update": [
			"green_einvoicing_fbr.fbr.sync.party_on_update",
			"green_einvoicing_fbr.setup.company.on_company_update",
		],
	},
	"Sales Invoice": _inv_events,
	"POS Invoice": _inv_events,
	"UOM": {"validate": "green_einvoicing_fbr.fbr.reference.uom_validate"},
	"Item": {"validate": "green_einvoicing_fbr.fbr.sync.sync_item"},
	"Customer": {
		"validate": "green_einvoicing_fbr.fbr.sync.sync_party",
		"on_update": "green_einvoicing_fbr.fbr.sync.party_on_update",
	},
	"Supplier": {
		"validate": "green_einvoicing_fbr.fbr.sync.sync_party",
		"on_update": "green_einvoicing_fbr.fbr.sync.party_on_update",
	},
	"Address": {"on_update": "green_einvoicing_fbr.fbr.sync.address_on_update"},
}

jinja = {
	"methods": [
		"green_einvoicing_fbr.fbr.print_utils.fbr_print_context",
		"green_einvoicing_fbr.fbr.print_utils.fbr_qr",
		"green_einvoicing_fbr.fbr.print_utils.fbr_purchase_context",
	]
}

scheduler_events = {
	"cron": {
		"*/10 * * * *": ["green_einvoicing_fbr.fbr.submit.retry_failed"],
	},
	"weekly": ["green_einvoicing_fbr.fbr.reference.weekly_sync"],
}
