import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from green_einvoicing_fbr.setup.custom_fields import OBSOLETE, get_custom_fields

# seeded so the app works before the first "Sync FBR Reference Data" (sync replaces/extends these)
SEED_UOMS = [
	"MT", "Bill of lading", "SET", "KWH", "40KG", "Liter", "SqY", "Bag", "KG", "MMBTU", "Meter",
	"Pcs", "Carat", "Cubic Metre", "Dozen", "Gram", "Gallon", "Kilogram", "Pound", "Timber Logs",
	"Numbers, pieces, units", "Packs", "Pair", "Square Foot", "Square Metre", "Thousand Unit",
	"Mega Watt", "Foot", "Barrels", "NO", "Others", "1000 kWh",
]

SEED_SALE_TYPES = [
	("Goods at standard rate (default)", "SN001", 1),
	("Steel melting and re-rolling", "SN003", 0),
	("Ship breaking", "SN004", 0),
	("Goods at Reduced Rate", "SN005", 0),
	("Exempt goods", "SN006", 0),
	("Goods at zero-rate", "SN007", 0),
	("3rd Schedule Goods", "SN008", 0),
	("Cotton ginners", "SN009", 0),
	("Telecommunication services", "SN010", 0),
	("Toll Manufacturing", "SN011", 0),
	("Petroleum Products", "SN012", 0),
	("Electricity Supply to Retailers", "SN013", 0),
	("Gas to CNG stations", "SN014", 0),
	("Mobile Phones", "SN015", 0),
	("Processing/ Conversion of Goods", "SN016", 0),
	("Goods (FED in ST Mode)", "SN017", 0),
	("Services (FED in ST Mode)", "SN018", 0),
	("Services", "SN019", 0),
	("Electric Vehicle", "SN020", 0),
	("Cement /Concrete Block", "SN021", 0),
	("Potassium Chlorate", "SN022", 0),
	("CNG Sales", "SN023", 0),
	("Goods as per SRO.297(|)/2023", "SN024", 0),
	("Non-Adjustable Supplies", "SN025", 0),
]


def after_install():
	run_setup()


def after_migrate():
	run_setup()


def run_setup():
	fields = {dt: f for dt, f in get_custom_fields().items() if frappe.db.exists("DocType", dt)}
	create_custom_fields(fields, ignore_validate=True, update=True)
	for dt, fields in OBSOLETE.items():
		for f in fields:
			name = frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": f})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	seed_reference()

	from green_einvoicing_fbr.fbr.reference import automap_uoms
	from green_einvoicing_fbr.setup.company import setup_company
	from green_einvoicing_fbr.setup.workspace import add_workspace_links

	automap_uoms()
	from green_einvoicing_fbr.fbr.sync import backfill
	from green_einvoicing_fbr.setup.workspace import OLD_REPORTS, remove_workspace_links

	backfill()
	remove_workspace_links(OLD_REPORTS)
	for r in OLD_REPORTS:
		if frappe.db.exists("Report", r):
			frappe.delete_doc("Report", r, ignore_permissions=True, force=True)
	for c in frappe.get_all("Company", filters={"country": "Pakistan"}, pluck="name"):
		try:
			setup_company(c)
		except Exception:
			frappe.log_error(title=f"Green FBR: setup {c}", message=frappe.get_traceback())
	add_workspace_links()
	set_default_print_formats()
	show_uom_in_item_grids()
	frappe.clear_cache()


DEFAULT_PRINT = {
	"Sales Invoice": "Green FBR Invoice",
	"POS Invoice": "Green FBR POS Receipt",
	"Purchase Invoice": "Green FBR Purchase Invoice",
}


# Items table of Sales / POS / Purchase Invoice: UOM always visible (site-wide property setters,
# so it survives a hard refresh). Column widths are re-balanced to stay within the 10-column grid.
ITEM_GRID = {
	"Sales Invoice Item": {"item_code": 3, "qty": 1, "uom": 1, "rate": 2, "amount": 2, "warehouse": 1},
	"POS Invoice Item": {"item_code": 3, "qty": 1, "uom": 1, "rate": 2, "amount": 2, "warehouse": 1},
	"Purchase Invoice Item": {"item_code": 3, "qty": 2, "uom": 1, "rate": 2, "amount": 2},
}


def show_uom_in_item_grids():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for dt, cols in ITEM_GRID.items():
		if not frappe.db.exists("DocType", dt):
			continue
		meta = frappe.get_meta(dt)
		for field, width in cols.items():
			if not meta.has_field(field):
				continue
			try:
				make_property_setter(dt, field, "in_list_view", 1, "Check", validate_fields_for_doctype=False)
				make_property_setter(dt, field, "columns", width, "Int", validate_fields_for_doctype=False)
			except Exception:
				frappe.log_error(title=f"Green FBR: grid {dt}.{field}", message=frappe.get_traceback())
		frappe.clear_cache(doctype=dt)


def set_default_print_formats():
	"""Make Green FBR the default print layout - only where no other default was chosen."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for dt, pf in DEFAULT_PRINT.items():
		if not frappe.db.exists("DocType", dt) or not frappe.db.exists("Print Format", pf):
			continue
		current = frappe.db.get_value(
			"Property Setter", {"doc_type": dt, "property": "default_print_format"}, "value"
		)
		if current and current != pf and frappe.db.exists("Print Format", current):
			continue  # user/other app already chose a default - respect it
		make_property_setter(dt, None, "default_print_format", pf, "Data", for_doctype=True, validate_fields_for_doctype=False)

	# POS screen prints with POS Profile > Print Format
	receipt = DEFAULT_PRINT["POS Invoice"]
	if frappe.db.exists("Print Format", receipt) and frappe.db.exists("DocType", "POS Profile"):
		make_property_setter("POS Profile", "print_format", "default", receipt, "Text", validate_fields_for_doctype=False)
		pk = frappe.get_all("Company", filters={"country": "Pakistan"}, pluck="name")
		if pk:
			for prof in frappe.get_all(
				"POS Profile", filters={"company": ["in", pk]}, fields=["name", "print_format"]
			):
				if not prof.print_format or prof.print_format in ("POS Invoice", "Point of Sale"):
					frappe.db.set_value("POS Profile", prof.name, "print_format", receipt, update_modified=False)


def seed_reference():
	for d in SEED_UOMS:
		if not frappe.db.exists("FBR UOM", d):
			frappe.get_doc({"doctype": "FBR UOM", "uom_description": d}).insert(
				ignore_permissions=True, ignore_if_duplicate=True
			)
	for desc, sn, dflt in SEED_SALE_TYPES:
		if not frappe.db.exists("FBR Sale Type", desc):
			frappe.get_doc(
				{"doctype": "FBR Sale Type", "sale_type": desc, "scenario_id": sn, "is_default": dflt}
			).insert(ignore_permissions=True, ignore_if_duplicate=True)
	if not frappe.db.exists("FBR Sale Type", {"is_default": 1}):
		frappe.db.set_value("FBR Sale Type", "Goods at standard rate (default)", "is_default", 1)


def before_uninstall():
	from green_einvoicing_fbr.setup.workspace import remove_workspace_links

	remove_workspace_links()
	for dt, pf in DEFAULT_PRINT.items():
		frappe.db.delete("Property Setter", {"doc_type": dt, "property": "default_print_format", "value": pf})
	frappe.db.delete("Property Setter", {"doc_type": "POS Profile", "field_name": "print_format", "property": "default"})
	for dt, fields in get_custom_fields().items():
		for f in fields:
			name = frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": f["fieldname"]})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	frappe.clear_cache()
