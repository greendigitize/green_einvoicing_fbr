from green_einvoicing_fbr.fbr.utils import PROVINCES

FOOTER = (
	'<div style="margin-top:18px;padding-top:10px;border-top:1px solid #bbf7d0;'
	'display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;font-size:12px;color:#15803d;">'
	'<span><a href="mailto:greendigitize@gmail.com" style="color:#15803d;font-weight:600;">greendigitize@gmail.com</a>'
	" by <b>HAFIZ SAQIB</b> &nbsp;&middot;&nbsp; &copy; 2026 Green Digitize</span>"
	"<span>Made with &#128157; from Pakistan</span></div>"
)

SCENARIO_OPTIONS = "\n" + "\n".join(f"SN{i:03d}" for i in range(1, 29))
PK_ADMIN = "eval:doc.country=='Pakistan' && frappe.user.has_role('System Manager')"


def last_field(doctype):
	"""Last field of the doctype (excluding ours) so our tab goes AFTER all native tabs (e.g. after Dashboard)."""
	import frappe

	if not frappe.db.exists("DocType", doctype):
		return None
	meta = frappe.get_meta(doctype)
	fields = [df.fieldname for df in meta.fields if not (df.fieldname or "").startswith("fbr_")]
	return fields[-1] if fields else None


def _invoice_fields(doctype):
	ro = {"read_only": 1, "allow_on_submit": 1, "no_copy": 1, "print_hide": 1}
	return [
		{"fieldname": "fbr_tab", "label": "FBR", "fieldtype": "Tab Break", "insert_after": last_field(doctype)},
		{
			"fieldname": "fbr_status",
			"label": "FBR Status",
			"fieldtype": "Select",
			"options": "\nPending\nValid\nInvalid\nFailed",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": "fbr_tab",
			**ro,
		},
		{"fieldname": "fbr_invoice_number", "label": "FBR Invoice No", "fieldtype": "Data", "insert_after": "fbr_status", **ro},
		{"fieldname": "fbr_datetime", "label": "FBR Reported On", "fieldtype": "Datetime", "insert_after": "fbr_invoice_number", **ro},
		{"fieldname": "fbr_error", "label": "FBR Message", "fieldtype": "Small Text", "insert_after": "fbr_datetime", **ro},
		{"fieldname": "fbr_col", "fieldtype": "Column Break", "insert_after": "fbr_error"},
		{"fieldname": "fbr_qr_html", "label": "FBR QR", "fieldtype": "HTML", "insert_after": "fbr_col"},
		{
			"fieldname": "fbr_scenario_id",
			"label": "Sandbox Scenario",
			"fieldtype": "Select",
			"options": SCENARIO_OPTIONS,
			"allow_on_submit": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": "Sandbox / Offline Test only. Blank = auto from Item > FBR Sale Type (filled after sending).",
			"insert_after": "fbr_qr_html",
		},
		{
			"fieldname": "fbr_response_section",
			"label": "FBR JSON",
			"fieldtype": "Section Break",
			"collapsible": 0,
			"insert_after": "fbr_scenario_id",
		},
		{"fieldname": "fbr_json_html", "label": "FBR JSON", "fieldtype": "HTML", "insert_after": "fbr_response_section"},
		{
			"fieldname": "fbr_response",
			"label": "FBR Log",
			"fieldtype": "Code",
			"options": "JSON",
			"hidden": 1,
			"insert_after": "fbr_json_html",
			**ro,
		},
	]


def _party_fields(doctype, tab, label):
	return [
		{"fieldname": tab, "label": label, "fieldtype": "Tab Break", "insert_after": last_field(doctype)},
		{"fieldname": "fbr_party_sb", "label": "FBR Details", "fieldtype": "Section Break", "insert_after": tab},
		{
			"fieldname": "fbr_ntn_cnic",
			"label": "NTN / CNIC",
			"fieldtype": "Data",
			"description": "NTN 7 digits or CNIC 13 digits. Same as native Tax ID - both stay in sync.",
			"insert_after": "fbr_party_sb",
		},
		{"fieldname": "fbr_strn", "label": "STRN (Sales Tax Reg. No)", "fieldtype": "Data", "insert_after": "fbr_ntn_cnic"},
		{"fieldname": "fbr_party_cb", "fieldtype": "Column Break", "insert_after": "fbr_strn"},
		{
			"fieldname": "fbr_registration_type",
			"label": "FBR Registration",
			"fieldtype": "Select",
			"options": "\nRegistered\nUnregistered",
			"description": "Registered = NTN/CNIC, STRN, Province and Address are required. Auto-updated from FBR.",
			"insert_after": "fbr_party_cb",
		},
		{"fieldname": "fbr_addr_sb", "label": "FBR Address", "fieldtype": "Section Break", "insert_after": "fbr_registration_type"},
		{"fieldname": "fbr_address_line1", "label": "Address Line", "fieldtype": "Data", "insert_after": "fbr_addr_sb"},
		{"fieldname": "fbr_city", "label": "City", "fieldtype": "Data", "insert_after": "fbr_address_line1"},
		{"fieldname": "fbr_addr_cb", "fieldtype": "Column Break", "insert_after": "fbr_city"},
		{
			"fieldname": "fbr_province",
			"label": "Province",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(PROVINCES),
			"description": "",
			"insert_after": "fbr_addr_cb",
		},
		{
			"fieldname": "fbr_address",
			"label": "Linked Address",
			"fieldtype": "Link",
			"options": "Address",
			"read_only": 1,
			"description": "Native ERPNext Address - created / updated automatically from these fields.",
			"insert_after": "fbr_province",
		},
	]


def get_custom_fields():
	return {
		"Company": [
			{
				"fieldname": "fbr_tab",
				"label": "Green FBR Compliance",
				"fieldtype": "Tab Break",
				"depends_on": PK_ADMIN,
				"insert_after": last_field("Company"),
			},
			{
				"fieldname": "fbr_sb_main",
				"label": "FBR Digital Invoicing (PRAL)",
				"fieldtype": "Section Break",
				"depends_on": PK_ADMIN,
				"insert_after": "fbr_tab",
			},
			{
				"fieldname": "fbr_enabled",
				"label": "Enable FBR Digital Invoicing",
				"fieldtype": "Check",
				"default": "1",
				"insert_after": "fbr_sb_main",
			},
			{
				"fieldname": "fbr_environment",
				"label": "Environment",
				"fieldtype": "Select",
				"options": "Sandbox\nProduction\nOffline Test",
				"default": "Sandbox",
				"description": "Offline Test = FBR simulated inside the app (no IRIS needed). Numbers start with TEST.",
				"insert_after": "fbr_enabled",
			},
			{
				"fieldname": "fbr_submission",
				"label": "Invoice Submission",
				"fieldtype": "Select",
				"options": "Automatic\nManual",
				"default": "Automatic",
				"description": "Automatic = sent to FBR on Submit. Manual = Send to FBR button on the invoice / list.",
				"insert_after": "fbr_environment",
			},
			{"fieldname": "fbr_cb_1", "fieldtype": "Column Break", "insert_after": "fbr_submission"},
			{
				"fieldname": "fbr_sandbox_token",
				"label": "Sandbox Token",
				"fieldtype": "Password",
				"length": 255,
				"insert_after": "fbr_cb_1",
			},
			{
				"fieldname": "fbr_production_token",
				"label": "Production Token",
				"fieldtype": "Password",
				"length": 255,
				"insert_after": "fbr_sandbox_token",
			},
			{
				"fieldname": "fbr_di_logo",
				"label": "FBR Digital Invoicing Logo (print)",
				"fieldtype": "Attach Image",
				"description": "Upload the official FBR DI logo once - it prints beside the QR.",
				"insert_after": "fbr_production_token",
			},
			{"fieldname": "fbr_seller_sb", "label": "Seller Details", "fieldtype": "Section Break", "depends_on": PK_ADMIN, "insert_after": "fbr_di_logo"},
			{
				"fieldname": "fbr_ntn_cnic",
				"label": "NTN / CNIC",
				"fieldtype": "Data",
				"description": "NTN 7 digits or CNIC 13 digits. Same as native Tax ID - both stay in sync.",
				"insert_after": "fbr_seller_sb",
			},
			{"fieldname": "fbr_seller_cb", "fieldtype": "Column Break", "insert_after": "fbr_ntn_cnic"},
			{"fieldname": "fbr_strn", "label": "STRN (Sales Tax Reg. No)", "fieldtype": "Data", "insert_after": "fbr_seller_cb"},
			{"fieldname": "fbr_addr_sb", "label": "Seller Address", "fieldtype": "Section Break", "depends_on": PK_ADMIN, "insert_after": "fbr_strn"},
			{"fieldname": "fbr_address_line1", "label": "Address Line", "fieldtype": "Data", "insert_after": "fbr_addr_sb"},
			{"fieldname": "fbr_city", "label": "City", "fieldtype": "Data", "insert_after": "fbr_address_line1"},
			{"fieldname": "fbr_addr_cb", "fieldtype": "Column Break", "insert_after": "fbr_city"},
			{
				"fieldname": "fbr_province",
				"label": "Province",
				"fieldtype": "Select",
				"options": "\n" + "\n".join(PROVINCES),
				"description": "",
				"insert_after": "fbr_addr_cb",
			},
			{
				"fieldname": "fbr_address",
				"label": "Linked Address",
				"fieldtype": "Link",
				"options": "Address",
				"read_only": 1,
				"description": "Native Company Address - created / updated automatically from these fields.",
				"insert_after": "fbr_province",
			},
			{"fieldname": "fbr_sb_footer", "fieldtype": "Section Break", "depends_on": PK_ADMIN, "insert_after": "fbr_address"},
			{"fieldname": "fbr_copyright", "fieldtype": "HTML", "options": FOOTER, "insert_after": "fbr_sb_footer"},
		],
		"Sales Invoice": _invoice_fields("Sales Invoice"),
		"POS Invoice": _invoice_fields("POS Invoice"),
		"Item": [
			{"fieldname": "fbr_item_tab", "label": "Green FBR Item", "fieldtype": "Tab Break", "insert_after": last_field("Item")},
			{"fieldname": "fbr_item_sb", "label": "FBR Item Master", "fieldtype": "Section Break", "insert_after": "fbr_item_tab"},
			{
				"fieldname": "fbr_hs_code",
				"label": "HS Code (PCT)",
				"fieldtype": "Link",
				"options": "Customs Tariff Number",
				"description": "Same as native Customs Tariff Number - both stay in sync.",
				"insert_after": "fbr_item_sb",
			},
			{
				"fieldname": "fbr_hs_uom",
				"label": "FBR UOM (for this HS Code)",
				"fieldtype": "Data",
				"read_only": 1,
				"fetch_from": "fbr_hs_code.fbr_uom",
				"insert_after": "fbr_hs_code",
			},
			{
				"fieldname": "fbr_sale_type",
				"label": "FBR Sale Type",
				"fieldtype": "Link",
				"options": "FBR Sale Type",
				"description": "Blank = Goods at standard rate (default).",
				"insert_after": "fbr_hs_uom",
			},
			{"fieldname": "fbr_item_cb", "fieldtype": "Column Break", "insert_after": "fbr_sale_type"},
			{
				"fieldname": "fbr_retail_price",
				"label": "Retail Price / MRP (3rd Schedule)",
				"fieldtype": "Currency",
				"depends_on": "eval:(doc.fbr_sale_type||'').toLowerCase().indexOf('schedule')>=0",
				"insert_after": "fbr_item_cb",
			},
			{
				"fieldname": "fbr_sro_schedule_no",
				"label": "SRO / Schedule No",
				"fieldtype": "Data",
				"depends_on": "eval:doc.fbr_sale_type && doc.fbr_sale_type.toLowerCase().indexOf('standard')<0",
				"insert_after": "fbr_retail_price",
			},
			{
				"fieldname": "fbr_sro_item_serial_no",
				"label": "SRO Item Serial No",
				"fieldtype": "Data",
				"depends_on": "eval:doc.fbr_sale_type && doc.fbr_sale_type.toLowerCase().indexOf('standard')<0",
				"insert_after": "fbr_sro_schedule_no",
			},
		],
		"Customer": _party_fields("Customer", "fbr_customer_tab", "Green FBR Customer"),
		"Supplier": _party_fields("Supplier", "fbr_supplier_tab", "Green FBR Supplier"),
		"UOM": [
			{
				"fieldname": "fbr_uom",
				"label": "FBR UOM",
				"fieldtype": "Link",
				"options": "FBR UOM",
				"description": "Auto-mapped. Used for FBR Digital Invoicing.",
				"insert_after": "uom_name",
			}
		],
		"Customs Tariff Number": [
			{
				"fieldname": "fbr_uom",
				"label": "FBR UOM",
				"fieldtype": "Link",
				"options": "FBR UOM",
				"description": "Auto-fetched from FBR for this HS Code.",
				"insert_after": "description",
			}
		],
		"Account": [
			{
				"fieldname": "fbr_tax_type",
				"label": "FBR Tax Type",
				"fieldtype": "Select",
				"options": "\nSales Tax\nFurther Tax\nExtra Tax\nFED\nST Withheld\nInput Tax\nST Withholding Payable\nProvincial Sales Tax\nAdvance Income Tax",
				"depends_on": "eval:doc.account_type=='Tax' && !doc.is_group",
				"insert_after": "tax_rate",
			}
		],
	}


# fields from older versions that are no longer used
OBSOLETE = {"Company": ["fbr_sb_status", "fbr_status_html", "fbr_stage_html"]}
