"""Offline Test mode: a local FBR simulator.

Checks the JSON against the rules of the PRAL DI API v1.12 (fields, formats, arithmetic, master lists)
and answers in the same shape as FBR. Invoice numbers start with "TEST" so they can never be
mistaken for real FBR numbers. Nothing leaves the server.
"""

import json
import re
import time

import frappe
from frappe.utils import cstr, flt, getdate, now_datetime, nowdate

from green_einvoicing_fbr.fbr.utils import PROVINCES

TOL = 1.0  # rupee tolerance, like FBR rounding


def _num(v):
	if v in ("", None):
		return 0.0
	return flt(v)


def _ntn_ok(v):
	return bool(re.fullmatch(r"\d{7}|\d{9}|\d{13}", cstr(v)))


def check(payload):
	# payload is used inside item checks too
	"""Returns (header_errors, item_errors{idx: [..]}, warnings)."""
	h, items_err, warn = [], {}, []
	p = payload or {}
	provinces = {x.lower() for x in PROVINCES}
	sale_types = {x.lower() for x in frappe.get_all("FBR Sale Type", pluck="name")}
	uoms = {x.lower() for x in frappe.get_all("FBR UOM", pluck="name")}

	if p.get("invoiceType") not in ("Sale Invoice", "Debit Note"):
		h.append(("0001", "invoiceType must be 'Sale Invoice' or 'Debit Note'"))
	try:
		d = getdate(p.get("invoiceDate"))
		if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cstr(p.get("invoiceDate"))):
			raise ValueError
		if d > getdate(nowdate()):
			h.append(("0002", "invoiceDate cannot be in the future"))
	except Exception:
		h.append(("0002", "invoiceDate must be YYYY-MM-DD"))
	if not _ntn_ok(p.get("sellerNTNCNIC")):
		h.append(("0003", "sellerNTNCNIC must be 7 digits (NTN) or 13 digits (CNIC)"))
	for f in ("sellerBusinessName", "sellerAddress", "buyerBusinessName", "buyerAddress"):
		if not cstr(p.get(f)).strip():
			h.append(("0004", f"{f} is required"))
	if cstr(p.get("sellerAddress")).strip().lower() in ("pakistan", "n/a", "na", "-"):
		h.append(("0004", "sellerAddress must be the full business address, not only the country"))
	for f in ("sellerProvince", "buyerProvince"):
		if cstr(p.get(f)).lower() not in provinces:
			h.append(("0005", f"{f} '{cstr(p.get(f))}' is not a valid province"))
	reg = p.get("buyerRegistrationType")
	if reg not in ("Registered", "Unregistered"):
		h.append(("0006", "buyerRegistrationType must be Registered or Unregistered"))
	if reg == "Registered" and not _ntn_ok(p.get("buyerNTNCNIC")):
		h.append(("0007", "Registered buyer needs buyerNTNCNIC (7 or 13 digits)"))
	if p.get("buyerNTNCNIC") and not _ntn_ok(p.get("buyerNTNCNIC")):
		h.append(("0007", "buyerNTNCNIC must be 7 or 13 digits"))
	if p.get("invoiceType") == "Debit Note" and not cstr(p.get("invoiceRefNo")).strip():
		h.append(("0008", "Debit Note needs invoiceRefNo (original FBR invoice number)"))
	if "scenarioId" in p and not re.fullmatch(r"SN0(0[1-9]|1\d|2[0-8])", cstr(p.get("scenarioId"))):
		h.append(("0009", "scenarioId must be SN001 - SN028"))
	if not p.get("items"):
		h.append(("0010", "At least one item is required"))

	for i, it in enumerate(p.get("items") or [], start=1):
		e = []
		st_name = cstr(it.get("saleType"))
		stl = st_name.lower()
		if not re.fullmatch(r"\d{4}\.\d{4}", cstr(it.get("hsCode"))):
			e.append(("0052", f"Provide proper HS Code (format 0000.0000), got '{cstr(it.get('hsCode'))}'"))
		if not cstr(it.get("productDescription")).strip():
			e.append(("0011", "productDescription is required"))
		rate = cstr(it.get("rate"))
		if not (rate == "Exempt" or re.fullmatch(r"\d+(\.\d+)?%", rate)):
			e.append(("0046", f"Provide rate like '18%' or 'Exempt', got '{rate}'"))
		if cstr(it.get("uoM")).lower() not in uoms:
			e.append(("0012", f"uoM '{cstr(it.get('uoM'))}' is not an FBR UOM"))
		if _num(it.get("quantity")) <= 0:
			e.append(("0013", "quantity must be greater than 0"))
		if stl not in sale_types:
			e.append(("0014", f"saleType '{st_name}' is not a known FBR sale type"))

		value = _num(it.get("valueSalesExcludingST"))
		st = _num(it.get("salesTaxApplicable"))
		further = _num(it.get("furtherTax"))
		extra = _num(it.get("extraTax"))
		fed = _num(it.get("fedPayable"))
		fixed = _num(it.get("fixedNotifiedValueOrRetailPrice"))
		wh = _num(it.get("salesTaxWithheldAtSource"))
		if wh and abs(wh - st) > TOL:
			e.append(("0008", "salesTaxWithheldAtSource must be 0 or equal to salesTaxApplicable"))
		if value < 0 or st < 0:
			e.append(("0015", "values cannot be negative"))
		if abs(_num(it.get("totalValues")) - (value + st + further + extra + fed)) > TOL:
			e.append(("0016", "totalValues must equal value + salesTax + furtherTax + extraTax + fedPayable"))

		if rate == "Exempt" or "exempt" in stl:
			if st > TOL:
				e.append(("0017", "Exempt item cannot carry sales tax"))
		elif re.fullmatch(r"\d+(\.\d+)?%", rate):
			r = flt(rate[:-1])
			base = fixed if ("3rd schedule" in stl and fixed) else value
			if abs(base * r / 100 - st) > max(TOL, base * 0.0005):
				e.append(("0018", f"salesTaxApplicable {st:.2f} does not match {rate} of {base:.2f}"))
			if "zero" in stl and r != 0:
				e.append(("0019", "Zero-rate sale type must use rate 0%"))
			if "standard rate" in stl:
				allowed = {18.0}
				try:
					if getdate(payload.get("invoiceDate")) < getdate("2023-02-14"):
						allowed.add(17.0)
				except Exception:
					pass
				if r not in allowed:
					e.append(("0046", f"Goods at standard rate must be charged at 18% (got {rate}) - apply template 'Sales Tax 18%'"))
		if "3rd schedule" in stl and not fixed:
			e.append(("0020", "3rd Schedule goods need fixedNotifiedValueOrRetailPrice (retail price x qty)"))
		if ("reduced" in stl or "exempt" in stl) and not (
			cstr(it.get("sroScheduleNo")).strip() and cstr(it.get("sroItemSerialNo")).strip()
		):
			e.append(("0021", "Reduced / Exempt sale needs sroScheduleNo and sroItemSerialNo"))
		if reg == "Unregistered" and "standard" in stl and further <= 0:
			warn.append(f"Item {i}: unregistered buyer - Further Tax is usually charged (template '18% + Further Tax 4%')")
		if e:
			items_err[i] = e
	return h, items_err, warn


def simulate(payload, validate_only=False):
	h, ie, warn = check(payload)
	items = payload.get("items") or []
	valid = not h and not ie
	ms = int(time.time() * 1000)
	irn = f"TEST{cstr(payload.get('sellerNTNCNIC'))}DI{ms}" if (valid and not validate_only) else ""
	statuses = []
	for i in range(1, len(items) + 1):
		err = ie.get(i) or []
		statuses.append(
			{
				"itemSNo": str(i),
				"statusCode": "01" if err else "00",
				"status": "Invalid" if err else "Valid",
				"invoiceNo": f"{irn}-{i}" if irn else "",
				"errorCode": err[0][0] if err else "",
				"error": "; ".join(m for _c, m in err),
			}
		)
	resp = {
		"invoiceNumber": irn,
		"dated": str(now_datetime()),
		"simulated": "Offline Test - not sent to FBR",
		"validationResponse": {
			"statusCode": "00" if valid else "01",
			"status": "Valid" if valid else "Invalid",
			"errorCode": h[0][0] if h else "",
			"error": "; ".join(m for _c, m in h),
			"invoiceStatuses": statuses,
		},
	}
	if warn:
		resp["warnings"] = warn
	return 200, resp


def self_test(company=None, limit=20):
	"""bench --site SITE execute green_einvoicing_fbr.fbr.offline.self_test
	Builds the FBR JSON of recent submitted invoices and checks them - nothing is saved or sent."""
	from green_einvoicing_fbr.fbr.payload import build_payload

	filters = {"docstatus": 1, "is_consolidated": 0}
	companies = [company] if company else frappe.get_all("Company", filters={"country": "Pakistan"}, pluck="name")
	out = {"checked": 0, "valid": 0, "invalid": 0, "results": []}
	for c in companies:
		filters["company"] = c
		for name in frappe.get_all("Sales Invoice", filters=filters, pluck="name", order_by="posting_date desc", limit=int(limit)):
			doc = frappe.get_doc("Sales Invoice", name)
			try:
				payload = build_payload(doc, allow_remote=False)
				h, ie, warn = check(payload)
			except Exception as e:
				h, ie, warn = [("EXC", cstr(e))], {}, []
			ok = not h and not ie
			out["checked"] += 1
			out["valid" if ok else "invalid"] += 1
			out["results"].append(
				{
					"invoice": name,
					"company": c,
					"result": "Valid" if ok else "Invalid",
					"errors": [m for _c, m in h] + [f"item {k}: {m}" for k, v in ie.items() for _c, m in v],
					"warnings": warn,
				}
			)
	print(json.dumps(out, indent=1, default=str))
	return {"checked": out["checked"], "valid": out["valid"], "invalid": out["invalid"]}
