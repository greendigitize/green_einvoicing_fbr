"""Item-wise sales register for the FBR sales tax return (Annex-C style)."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from green_einvoicing_fbr.fbr.payload import build_items, get_buyer, get_seller, is_note


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not f.company:
		return get_columns(), []
	seller = get_seller(f.company)
	data = []
	for dt in [f.document_type] if f.document_type else ["Sales Invoice", "POS Invoice"]:
		if not frappe.db.has_column(dt, "fbr_status"):
			continue
		flt_ = {"company": f.company, "docstatus": 1}
		if f.from_date and f.to_date:
			flt_["posting_date"] = ["between", [getdate(f.from_date), getdate(f.to_date)]]
		if f.customer:
			flt_["customer"] = f.customer
		if dt == "Sales Invoice":
			flt_["is_consolidated"] = 0
		if f.fbr_status == "Not Sent":
			flt_["fbr_status"] = ["in", ["", "Pending"]]
		elif f.fbr_status:
			flt_["fbr_status"] = f.fbr_status
		for name in frappe.get_all(dt, filters=flt_, pluck="name", order_by="posting_date asc, name asc"):
			doc = frappe.get_doc(dt, name)
			buyer = get_buyer(doc, seller, allow_remote=False)
			if f.registration and buyer.reg != f.registration:
				continue
			sign = -1 if is_note(doc) else 1
			for p in build_items(doc, allow_remote=False):
				extra = flt(p["extraTax"] or 0)
				data.append(
					{
						"posting_date": doc.posting_date,
						"document_type": dt,
						"invoice": doc.name,
						"fbr_invoice_number": doc.get("fbr_invoice_number"),
						"invoice_type": "Debit Note" if sign < 0 else "Sale Invoice",
						"customer_name": buyer.name,
						"buyer_ntn": buyer.ntn,
						"buyer_reg": buyer.reg,
						"buyer_province": buyer.province,
						"hs_code": p["hsCode"],
						"description": p["productDescription"],
						"sale_type": p["saleType"],
						"uom": p["uoM"],
						"qty": sign * p["quantity"],
						"rate": p["rate"],
						"value": sign * p["valueSalesExcludingST"],
						"sales_tax": sign * p["salesTaxApplicable"],
						"further_tax": sign * p["furtherTax"],
						"extra_tax": sign * extra,
						"fed": sign * p["fedPayable"],
						"st_withheld": sign * p["salesTaxWithheldAtSource"],
						"total": sign * p["totalValues"],
						"fbr_status": doc.get("fbr_status") or "Pending",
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
		c("document_type", "Document", "Link", 100, "DocType"),
		c("invoice", "Invoice", "Dynamic Link", 150, "document_type"),
		c("fbr_invoice_number", "FBR Invoice No", "Data", 200),
		c("invoice_type", "Type", "Data", 90),
		c("customer_name", "Buyer", "Data", 160),
		c("buyer_ntn", "Buyer NTN/CNIC", "Data", 120),
		c("buyer_reg", "Registration", "Data", 105),
		c("buyer_province", "Province", "Data", 110),
		c("hs_code", "HS Code", "Data", 95),
		c("description", "Description", "Data", 170),
		c("sale_type", "Sale Type", "Data", 180),
		c("uom", "UOM", "Data", 110),
		c("qty", "Qty", "Float", 70),
		c("rate", "Rate", "Data", 70),
		c("value", "Value Excl. ST", "Currency", 120),
		c("sales_tax", "Sales Tax", "Currency", 110),
		c("further_tax", "Further Tax", "Currency", 100),
		c("extra_tax", "Extra Tax", "Currency", 95),
		c("fed", "FED", "Currency", 90),
		c("st_withheld", "ST Withheld", "Currency", 100),
		c("total", "Total", "Currency", 120),
		c("fbr_status", "FBR Status", "Data", 90),
	]
