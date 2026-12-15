"""Item-wise purchase register for input tax (Annex-A style)."""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate

from green_einvoicing_fbr.fbr.payload import item_taxes
from green_einvoicing_fbr.fbr.utils import clean_ntn, normalize_province


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not f.company:
		return get_columns(), []
	flt_ = {"company": f.company, "docstatus": 1}
	if f.from_date and f.to_date:
		flt_["posting_date"] = ["between", [getdate(f.from_date), getdate(f.to_date)]]
	if f.supplier:
		flt_["supplier"] = f.supplier
	data = []
	for name in frappe.get_all("Purchase Invoice", filters=flt_, pluck="name", order_by="posting_date asc, name asc"):
		doc = frappe.get_doc("Purchase Invoice", name)
		sup = frappe.db.get_value("Supplier", doc.supplier, ["tax_id", "supplier_name", "fbr_province", "fbr_registration_type"], as_dict=True) or {}
		ntn = clean_ntn(doc.get("tax_id") or sup.get("tax_id"))
		reg = sup.get("fbr_registration_type") or ("Registered" if ntn else "Unregistered")
		if f.registration and reg != f.registration:
			continue
		province = ""
		addr = doc.get("supplier_address")
		if addr and frappe.db.exists("Address", addr):
			a = frappe.db.get_value("Address", addr, ["state", "city"], as_dict=True)
			province = normalize_province(a.state, a.city) or ""
		province = province or sup.get("fbr_province") or ""
		sign = -1 if cint(doc.get("is_return")) else 1
		amounts, rates = item_taxes(doc, skip=("Advance Income Tax",))
		for r in doc.items:
			tx, rt = amounts.get(r.idx, {}), rates.get(r.idx, {})
			value = abs(flt(r.base_net_amount))
			inp = flt(tx.get("Input Tax", 0) + tx.get("Sales Tax", 0), 2)
			prov = flt(tx.get("Provincial Sales Tax"), 2)
			further = flt(tx.get("Further Tax"), 2)
			extra = flt(tx.get("Extra Tax"), 2)
			fed = flt(tx.get("FED"), 2)
			wh = flt(tx.get("ST Withholding Payable"), 2)
			rate = rt.get("Input Tax", rt.get("Sales Tax", rt.get("Provincial Sales Tax", 0)))
			data.append(
				{
					"posting_date": doc.posting_date,
					"invoice": doc.name,
					"bill_no": doc.get("bill_no"),
					"bill_date": doc.get("bill_date"),
					"supplier_name": doc.supplier_name or sup.get("supplier_name"),
					"supplier_ntn": ntn,
					"supplier_province": province,
					"hs_code": cstr(frappe.db.get_value("Item", r.item_code, "customs_tariff_number")),
					"description": r.item_name,
					"uom": r.uom,
					"qty": sign * abs(flt(r.qty)),
					"rate": ("%g%%" % flt(rate, 2)),
					"value": sign * value,
					"input_tax": sign * inp,
					"provincial_tax": sign * prov,
					"further_tax": sign * further,
					"extra_tax": sign * extra,
					"fed": sign * fed,
					"st_withheld": sign * wh,
					"total": sign * flt(value + inp + prov + further + extra + fed, 2),
				}
			)
	return get_columns(), data


def get_columns():
	c = lambda fn, label, ft="Data", w=110, opt=None: {
		"fieldname": fn,
		"label": _(label),
		"fieldtype": ft,
		"width": w,
		**({"options": opt} if opt else {}),
	}
	return [
		c("posting_date", "Date", "Date", 95),
		c("invoice", "Purchase Invoice", "Link", 150, "Purchase Invoice"),
		c("bill_no", "Supplier Invoice No", "Data", 130),
		c("bill_date", "Supplier Invoice Date", "Date", 110),
		c("supplier_name", "Supplier", "Data", 160),
		c("supplier_ntn", "Supplier NTN/CNIC", "Data", 125),
		c("supplier_province", "Province", "Data", 110),
		c("hs_code", "HS Code", "Data", 95),
		c("description", "Description", "Data", 170),
		c("uom", "UOM", "Data", 80),
		c("qty", "Qty", "Float", 70),
		c("rate", "Rate", "Data", 70),
		c("value", "Value Excl. ST", "Currency", 120),
		c("input_tax", "Input Sales Tax", "Currency", 115),
		c("provincial_tax", "Provincial Tax", "Currency", 110),
		c("further_tax", "Further Tax", "Currency", 100),
		c("extra_tax", "Extra Tax", "Currency", 95),
		c("fed", "FED", "Currency", 90),
		c("st_withheld", "ST Withheld (1/5)", "Currency", 115),
		c("total", "Total", "Currency", 120),
	]
