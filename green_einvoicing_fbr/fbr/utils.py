import re

import frappe
from frappe.utils import cint, cstr, flt, strip_html

PROVINCES = [
	"Punjab",
	"Sindh",
	"Khyber Pakhtunkhwa",
	"Balochistan",
	"Capital Territory",
	"Gilgit Baltistan",
	"Azad Jammu and Kashmir",
]

# order matters (specific first); city names act as fallback
_PROVINCE_KEYS = [
	("Capital Territory", ["capital territory", "islamabad", "ict", "federal capital"]),
	("Khyber Pakhtunkhwa", ["khyber", "k.p.k", "k.p.", "pakhtunkhwa", "kpk", "nwfp", "kp", "peshawar", "mardan", "abbottabad", "swat"]),
	("Gilgit Baltistan", ["gilgit", "baltistan", "skardu", "gb"]),
	("Azad Jammu and Kashmir", ["azad", "ajk", "kashmir", "muzaffarabad", "mirpur"]),
	("Balochistan", ["balochistan", "baluchistan", "quetta", "gwadar"]),
	("Sindh", ["sindh", "karachi", "hyderabad", "sukkur", "larkana"]),
	("Punjab", ["punjab", "lahore", "faisalabad", "rawalpindi", "multan", "gujranwala", "sialkot", "sargodha", "bahawalpur"]),
]

STD_SALE_TYPE = "Goods at standard rate (default)"
DEFAULT_UOM = "Numbers, pieces, units"


def normalize_province(*texts):
	for t in texts:
		t = cstr(t).lower()
		if not t:
			continue
		for prov, keys in _PROVINCE_KEYS:
			for k in keys:
				if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t):
					return prov
	return None


def clean_ntn(value):
	"""NTN -> 7 digits, CNIC -> 13 digits. '1234567-8' becomes '1234567'."""
	v = cstr(value).strip()
	m = re.match(r"^\s*(\d{7})\s*-\s*\d\s*$", v)
	if m:
		return m.group(1)
	return re.sub(r"\D", "", v)


def clean_text(html, maxlen=250):
	t = re.sub(r"<br\s*/?>", ", ", cstr(html), flags=re.I)
	t = strip_html(t)
	t = re.sub(r"\s*\n\s*", ", ", t)
	t = re.sub(r"(\s*,\s*)+", ", ", t).strip(" ,")
	return t[:maxlen]


def fmt_rate(rate):
	s = ("%f" % flt(rate, 4)).rstrip("0").rstrip(".")
	return (s or "0") + "%"


def get_company_flags(company):
	if not company:
		return frappe._dict()
	return frappe.db.get_value(
		"Company",
		company,
		["country", "fbr_enabled", "fbr_environment", "fbr_submission"],
		as_dict=True,
	) or frappe._dict()


def fbr_enabled(company):
	c = get_company_flags(company)
	return bool(c and c.country == "Pakistan" and cint(c.fbr_enabled))


def get_default_sale_type():
	name = frappe.db.get_value("FBR Sale Type", {"is_default": 1}, "name")
	return name or STD_SALE_TYPE


def find_fbr_uom(desc):
	if not desc:
		return None
	return frappe.db.exists("FBR UOM", desc)


_UOM_GUESS = [
	(["nos", "no", "number", "numbers", "unit", "units", "unit(s)", "each", "ea", "piece", "pieces", "pc", "pcs"], DEFAULT_UOM),
	(["kg", "kgs", "kilogram", "kilograms"], "KG"),
	(["gram", "grams", "g", "gm", "gms"], "Gram"),
	(["litre", "liter", "litres", "liters", "ltr", "l"], "Liter"),
	(["meter", "metre", "meters", "metres", "m", "mtr"], "Meter"),
	(["ton", "tons", "tonne", "tonnes", "mt", "metric ton"], "MT"),
	(["kwh", "kilowatt hour", "kilowatt-hour"], "KWH"),
	(["dozen", "dz", "doz"], "Dozen"),
	(["pair", "pairs"], "Pair"),
	(["set", "sets"], "SET"),
	(["box", "boxes", "pack", "packs", "packet", "packets", "pk", "carton", "ctn"], "Packs"),
	(["bag", "bags"], "Bag"),
	(["square meter", "square metre", "sq m", "sqm", "m2"], "Square Metre"),
	(["square foot", "square feet", "sq ft", "sqft", "ft2"], "Square Foot"),
	(["cubic meter", "cubic metre", "m3", "cbm"], "Cubic Metre"),
	(["foot", "feet", "ft"], "Foot"),
	(["gallon", "gallons", "gal"], "Gallon"),
	(["pound", "pounds", "lb", "lbs"], "Pound"),
	(["carat", "carats", "ct"], "Carat"),
	(["barrel", "barrels", "bbl"], "Barrels"),
	(["mmbtu"], "MMBTU"),
]


def guess_fbr_uom(uom_name):
	n = cstr(uom_name).strip().lower()
	if not n:
		return None
	direct = find_fbr_uom(uom_name)
	if direct:
		return direct
	for keys, target in _UOM_GUESS:
		if n in keys:
			return find_fbr_uom(target)
	return None


def map_uom(uom_name, allow_write=False):
	"""Native UOM -> FBR UOM. Uses UOM.fbr_uom, otherwise guesses and (optionally) saves the guess."""
	if not uom_name:
		return None
	v = frappe.db.get_value("UOM", uom_name, "fbr_uom")
	if v:
		return v
	g = guess_fbr_uom(uom_name)
	if g and allow_write and frappe.db.exists("UOM", uom_name):
		frappe.db.set_value("UOM", uom_name, "fbr_uom", g, update_modified=False)
	return g


def classify_account(account):
	"""Which FBR tax bucket an account belongs to (Account.fbr_tax_type, else by name)."""
	if not account:
		return None
	vals = frappe.db.get_value("Account", account, ["fbr_tax_type", "account_type"], as_dict=True) or {}
	if vals.get("fbr_tax_type"):
		return vals.get("fbr_tax_type")
	n = account.lower()
	if "236" in n or "advance income" in n:
		return "Advance Income Tax"
	if "on services" in n or "provincial" in n or re.search(r"\b(pra|srb|kpra|bra|ict)\b", n):
		return "Provincial Sales Tax"
	if "further" in n:
		return "Further Tax"
	if "extra tax" in n:
		return "Extra Tax"
	if re.search(r"(?<![a-z])fed(?![a-z])", n) or "excise" in n:
		return "FED"
	if "withholding payable" in n:
		return "ST Withholding Payable"
	if "withh" in n:
		return "ST Withheld"
	if "input" in n:
		return "Input Tax"
	if vals.get("account_type") == "Tax" or "sales tax" in n or "gst" in n:
		return "Sales Tax"
	return None


def fbr_province(name):
	"""Province text exactly as FBR's reference API (5.1) returns it, e.g. 'PUNJAB'. Uses the synced list when present."""
	if not name:
		return ""
	key = cstr(name).strip().lower().replace("-", " ")
	try:
		import json as _json

		synced = _json.loads(frappe.db.get_default("green_fbr_provinces") or "[]")
	except Exception:
		synced = []
	for desc in synced:
		d = cstr(desc).strip()
		dl = d.lower().replace("-", " ")
		if dl == key or normalize_province(d) == normalize_province(name):
			return d
	return cstr(name).strip().upper()


def ntn_ok(v):
	return len(cstr(v)) in (7, 9, 13)
