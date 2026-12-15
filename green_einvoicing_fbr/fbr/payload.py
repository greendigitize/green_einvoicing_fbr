"""Build the FBR Digital Invoicing JSON purely from native ERPNext data."""

import json
from collections import defaultdict

import frappe
from frappe.utils import cint, cstr, flt, getdate

from green_einvoicing_fbr.fbr.reference import get_hs_uom, live_registration
from green_einvoicing_fbr.fbr.utils import (
	DEFAULT_UOM,
	classify_account,
	clean_ntn,
	clean_text,
	fbr_province,
	fmt_rate,
	get_default_sale_type,
	map_uom,
	normalize_province,
)

SCENARIOS = [f"SN{i:03d}" for i in range(1, 29)]


def auto_scenario(sale_type, registered=True):
	s = cstr(sale_type).lower()
	rules = [
		(lambda: "fed" in s and "service" in s, "SN018"),
		(lambda: "fed" in s, "SN017"),
		(lambda: "steel" in s, "SN003"),
		(lambda: "ship" in s, "SN004"),
		(lambda: "reduced" in s, "SN005"),
		(lambda: "exempt" in s, "SN006"),
		(lambda: "zero" in s, "SN007"),
		(lambda: "3rd schedule" in s or "third schedule" in s, "SN008"),
		(lambda: "cotton" in s, "SN009"),
		(lambda: "telecom" in s, "SN010"),
		(lambda: "toll" in s, "SN011"),
		(lambda: "petroleum" in s, "SN012"),
		(lambda: "electricity" in s, "SN013"),
		(lambda: "gas to cng" in s, "SN014"),
		(lambda: "mobile" in s, "SN015"),
		(lambda: "processing" in s or "conversion" in s, "SN016"),
		(lambda: "electric vehicle" in s, "SN020"),
		(lambda: "cement" in s or "concrete" in s, "SN021"),
		(lambda: "potassium" in s, "SN022"),
		(lambda: "cng" in s, "SN023"),
		(lambda: "297" in s, "SN024"),
		(lambda: "non-adjustable" in s or "drug" in s, "SN025"),
		(lambda: "service" in s, "SN019"),
	]
	for test, sn in rules:
		if test():
			return sn
	return "SN001" if registered else "SN002"


# ------------------------------------------------------------------ seller / buyer
def _address(name):
	if not name or not frappe.db.exists("Address", name):
		return None
	return frappe.get_cached_doc("Address", name)


def _addr_text(a):
	return ", ".join([x for x in [a.address_line1, a.address_line2, a.city] if x])[:250]


def get_seller(company):
	c = frappe.get_doc("Company", company)
	a = None
	try:
		from frappe.contacts.doctype.address.address import get_company_address

		ca = get_company_address(company)
		a = _address(ca.company_address if ca else None)
	except Exception:
		a = None
	province = c.get("fbr_province") or (normalize_province(a.state, a.city) if a else None)
	return frappe._dict(
		ntn=clean_ntn(c.tax_id),
		name=c.company_name,
		province=province,
		address=(_addr_text(a) if a else "")
		or ", ".join(x for x in [c.get("fbr_address_line1"), c.get("fbr_city")] if x),
		currency=c.default_currency,
		doc=c,
	)


def get_buyer(doc, seller, conf=None, allow_remote=False):
	cust = frappe.get_doc("Customer", doc.customer) if doc.get("customer") else None
	ntn = clean_ntn(doc.get("tax_id") or (cust.tax_id if cust else ""))

	reg = None
	if ntn and allow_remote:
		reg = live_registration(ntn, cust.name if cust else None, conf=conf)
	if not reg and cust:
		reg = cust.get("fbr_registration_type")
	if not reg:
		reg = "Registered" if ntn else "Unregistered"

	addr_name = doc.get("customer_address") or doc.get("shipping_address_name")
	if not addr_name and cust:
		try:
			from frappe.contacts.doctype.address.address import get_default_address

			addr_name = get_default_address("Customer", cust.name)
		except Exception:
			addr_name = None
	a = _address(addr_name)
	province = normalize_province(a.state, a.city, a.address_line1) if a else None
	address = _addr_text(a) if a else clean_text(doc.get("address_display"))
	if not address and cust and cust.get("fbr_address_line1"):
		address = ", ".join(x for x in [cust.get("fbr_address_line1"), cust.get("fbr_city")] if x)
	province_source = "address" if province else ("customer" if (cust and cust.get("fbr_province")) else "seller")
	return frappe._dict(
		province_source=province_source,
		ntn=ntn,
		name=cstr(doc.get("customer_name") or doc.get("customer") or "Walk-in Customer")[:250],
		province=province or (cust.get("fbr_province") if cust else None) or seller.province,
		address=address or "N/A",
		reg=reg,
	)


# ------------------------------------------------------------------ taxes per item
SALES_SKIP = ("Input Tax", "ST Withholding Payable", "Advance Income Tax")


def item_taxes(doc, skip=SALES_SKIP):
	rows = doc.get("items") or []
	nets = {r.idx: abs(flt(r.base_net_amount)) for r in rows}
	total_net = sum(nets.values())
	amounts = {r.idx: defaultdict(float) for r in rows}
	rates = {r.idx: {} for r in rows}

	for t in doc.get("taxes") or []:
		tt = classify_account(t.account_head)
		if not tt or tt in skip:
			continue
		total = abs(flt(t.base_tax_amount_after_discount_amount)) or abs(flt(t.base_tax_amount))
		alloc = {}
		for r in rows:
			irates = r.get("item_tax_rate") or {}
			if isinstance(irates, str):
				try:
					irates = json.loads(irates or "{}")
				except Exception:
					irates = {}
			if t.charge_type == "On Net Total":
				rate = abs(flt(irates.get(t.account_head, t.rate)))
				alloc[r.idx] = nets[r.idx] * rate / 100.0
				rates[r.idx].setdefault(tt, rate)
			else:
				alloc[r.idx] = (total * nets[r.idx] / total_net) if total_net else 0
				rates[r.idx].setdefault(tt, abs(flt(t.rate)) or ((total / total_net * 100.0) if total_net else 0))
		diff = total - sum(alloc.values())
		if alloc and abs(diff) >= 0.005:
			big = max(alloc, key=lambda k: nets[k])
			alloc[big] += diff
		for k, v in alloc.items():
			amounts[k][tt] += v
	return amounts, rates


# ------------------------------------------------------------------ items
def resolve_uom(r, stock_uom, hs, conf, allow_remote, memo):
	m_line = map_uom(r.get("uom") or stock_uom, allow_write=allow_remote)
	m_stock = map_uom(r.get("stock_uom") or stock_uom, allow_write=allow_remote)
	hs_uom = get_hs_uom(hs, conf=conf, allow_remote=allow_remote, memo=memo)
	qty, stock_qty = abs(flt(r.qty)), abs(flt(r.get("stock_qty") or r.qty))
	if hs_uom:
		if m_line and m_line.lower() == hs_uom.lower():
			return hs_uom, qty
		if m_stock and m_stock.lower() == hs_uom.lower():
			return hs_uom, stock_qty
		return hs_uom, qty
	return (m_line or m_stock or DEFAULT_UOM), qty


def build_items(doc, conf=None, allow_remote=False):
	amounts, rates = item_taxes(doc)
	default_sale_type = get_default_sale_type()
	conv = flt(doc.get("conversion_rate")) or 1
	memo, out = {}, []
	for r in doc.get("items") or []:
		it = frappe.db.get_value(
			"Item",
			r.item_code,
			["customs_tariff_number", "fbr_sale_type", "fbr_retail_price", "fbr_sro_schedule_no", "fbr_sro_item_serial_no", "stock_uom"],
			as_dict=True,
		) or frappe._dict()
		hs = cstr(it.customs_tariff_number).strip()
		sale_type = it.fbr_sale_type or default_sale_type
		stl = sale_type.lower()
		tx, rt = amounts.get(r.idx, {}), rates.get(r.idx, {})

		value = flt(abs(flt(r.base_net_amount)), 2)
		st = flt(tx.get("Sales Tax", 0) + tx.get("Provincial Sales Tax", 0), 2)
		further = flt(tx.get("Further Tax"), 2)
		extra = flt(tx.get("Extra Tax"), 2)
		fed = flt(tx.get("FED"), 2)
		# DI v1.12 (error 0008): withheld must be 0 or equal to salesTaxApplicable
		withheld = st if flt(tx.get("ST Withheld"), 2) > 0 else 0.0
		rate_str = "Exempt" if "exempt" in stl else fmt_rate(rt.get("Sales Tax", rt.get("Provincial Sales Tax", 0)))

		uom, qty = resolve_uom(r, it.stock_uom, hs, conf, allow_remote, memo)

		fixed = 0.0
		if "3rd schedule" in stl or "third schedule" in stl:
			if flt(it.fbr_retail_price):
				fixed = flt(it.fbr_retail_price) * abs(flt(r.get("stock_qty") or r.qty))
			else:
				fixed = flt(r.get("base_price_list_rate") or r.base_rate) * abs(flt(r.qty))
		discount = abs(flt(r.get("discount_amount"))) * abs(flt(r.qty)) * conv

		out.append(
			{
				"hsCode": hs,
				"productDescription": cstr(r.item_name or r.item_code)[:250],
				"rate": rate_str,
				"uoM": uom,
				"quantity": flt(qty, 4),
				"totalValues": flt(value + st + further + extra + fed, 2),
				"valueSalesExcludingST": value,
				"fixedNotifiedValueOrRetailPrice": flt(fixed, 2),
				"salesTaxApplicable": st,
				"salesTaxWithheldAtSource": withheld,
				"extraTax": extra if extra else "",
				"furtherTax": further,
				"sroScheduleNo": cstr(it.fbr_sro_schedule_no),
				"fedPayable": fed,
				"discount": flt(discount, 2),
				"saleType": sale_type,
				"sroItemSerialNo": cstr(it.fbr_sro_item_serial_no),
			}
		)
	return out


def is_note(doc):
	return bool(cint(doc.get("is_return")) or cint(doc.get("is_debit_note")))


def build_payload(doc, conf=None, allow_remote=False):
	seller = get_seller(doc.company)
	buyer = get_buyer(doc, seller, conf=conf, allow_remote=allow_remote)
	items = build_items(doc, conf=conf, allow_remote=allow_remote)

	ref_no = ""
	if is_note(doc) and doc.get("return_against"):
		ref_no = cstr(frappe.db.get_value(doc.doctype, doc.return_against, "fbr_invoice_number"))

	payload = {
		"invoiceType": "Debit Note" if is_note(doc) else "Sale Invoice",
		"invoiceDate": str(getdate(doc.posting_date)),
		"sellerNTNCNIC": seller.ntn,
		"sellerBusinessName": seller.name,
		"sellerProvince": fbr_province(seller.province),
		"sellerAddress": seller.address,
		"buyerNTNCNIC": buyer.ntn,
		"buyerBusinessName": buyer.name,
		"buyerProvince": fbr_province(buyer.province),
		"buyerAddress": buyer.address,
		"buyerRegistrationType": buyer.reg,
		"invoiceRefNo": ref_no,
	}
	sandbox = conf.sandbox if conf else (seller.doc.get("fbr_environment") or "Sandbox") != "Production"
	if sandbox:
		sn = doc.get("fbr_scenario_id")
		if not sn and items:
			stored = frappe.db.get_value("FBR Sale Type", items[0]["saleType"], "scenario_id")
			sn = stored if stored and stored not in ("SN001", "SN002") else auto_scenario(
				items[0]["saleType"], buyer.reg == "Registered"
			)
		payload["scenarioId"] = sn or "SN001"
	payload["items"] = items
	return payload
