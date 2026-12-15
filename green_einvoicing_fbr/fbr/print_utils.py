"""Jinja helpers for the Green FBR print format (no network calls here)."""

import base64
import io

import frappe
from frappe.utils import cstr, flt, fmt_money, format_datetime, formatdate

from green_einvoicing_fbr.fbr.payload import build_items, get_buyer, get_seller, is_note


def fbr_qr(text, scale=8):
	"""PNG data-URI of a QR (version 2, 25x25) for the FBR Invoice No."""
	text = cstr(text).strip()
	if not text:
		return ""
	try:
		import pyqrcode

		try:
			q = pyqrcode.create(text, error="M", version=2, mode="binary")
		except Exception:
			q = pyqrcode.create(text, error="M")
		return "data:image/png;base64," + q.png_as_base64_str(scale=scale, quiet_zone=1)
	except Exception:
		pass
	try:
		import qrcode

		q = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=scale, border=1)
		q.add_data(text)
		q.make(fit=True)
		buf = io.BytesIO()
		q.make_image().save(buf, format="PNG")
		return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
	except Exception:
		return ""


# premium emerald + champagne gold (sales) / charcoal + slate gray (purchase)
GREEN = frappe._dict(main="#1d5c45", accent="#c2a25d", soft="#f3f8f5", line="#cfe1d7", total="#a8853f")
GRAY = frappe._dict(main="#3d434d", accent="#9aa1ab", soft="#f4f5f7", line="#d8dbe0", total="#5b626d")


def _m(v, cur=None):
	return fmt_money(flt(v, 2), precision=2)


def fbr_print_context(doc):
	seller = get_seller(doc.company)
	buyer = get_buyer(doc, seller, allow_remote=False)
	items = build_items(doc, allow_remote=False)
	tot = {"value": 0, "st": 0, "further": 0, "extra": 0, "fed": 0, "total": 0}
	lines = []
	for row, p in zip(doc.get("items") or [], items):
		extra = flt(p["extraTax"] or 0)
		tot["value"] += p["valueSalesExcludingST"]
		tot["st"] += p["salesTaxApplicable"]
		tot["further"] += p["furtherTax"]
		tot["extra"] += extra
		tot["fed"] += p["fedPayable"]
		tot["total"] += p["totalValues"]
		lines.append(
			frappe._dict(
				idx=row.idx,
				item_code=row.item_code,
				item_name=row.item_name,
				hs=p["hsCode"],
				uom=p["uoM"],
				qty=("%g" % p["quantity"]),
				price=_m(abs(flt(row.base_net_rate))),
				value=_m(p["valueSalesExcludingST"]),
				rate=p["rate"],
				st=_m(p["salesTaxApplicable"]),
				other=_m(p["furtherTax"] + extra + p["fedPayable"]),
				total=_m(p["totalValues"]),
			)
		)
	grand = abs(flt(doc.get("base_rounded_total") or doc.get("base_grand_total")))
	rounding = abs(flt(doc.get("base_rounding_adjustment")))
	irn = cstr(doc.get("fbr_invoice_number"))
	logo = seller.doc.get("fbr_di_logo") or ""
	return frappe._dict(
		mode="sales",
		c=GREEN,
		bill_date="",
		title="DEBIT NOTE" if is_note(doc) else "SALES TAX INVOICE",
		seller=seller,
		buyer=buyer,
		lines=lines,
		has_other=bool(tot["further"] or tot["extra"] or tot["fed"]),
		t={k: _m(v) for k, v in tot.items()},
		raw=tot,
		grand=_m(grand),
		rounding=_m(rounding) if rounding else "",
		discount=_m(abs(flt(doc.get("base_discount_amount")))) if flt(doc.get("base_discount_amount")) else "",
		currency=seller.currency or "PKR",
		in_words=doc.get("base_in_words") or doc.get("in_words") or "",
		irn=irn,
		qr=fbr_qr(irn) if irn else "",
		logo=logo,
		status=doc.get("fbr_status") or "",
		reported_on=format_datetime(doc.get("fbr_datetime")) if doc.get("fbr_datetime") else "",
		date=formatdate(doc.posting_date),
		due=formatdate(doc.get("due_date")) if doc.get("due_date") else "",
		ref=doc.get("return_against") or "",
		ref_irn=cstr(frappe.db.get_value(doc.doctype, doc.return_against, "fbr_invoice_number"))
		if doc.get("return_against")
		else "",
	)


def fbr_purchase_context(doc):
	"""Same layout data for a Purchase Invoice: supplier = seller, our company = buyer (black / gray)."""
	from frappe.utils import cint

	from green_einvoicing_fbr.fbr.payload import _addr_text, _address, item_taxes
	from green_einvoicing_fbr.fbr.utils import DEFAULT_UOM, clean_ntn, fmt_rate, map_uom, normalize_province

	company = get_seller(doc.company)
	sup = frappe.db.get_value(
		"Supplier",
		doc.supplier,
		["supplier_name", "tax_id", "fbr_province", "fbr_registration_type", "fbr_address_line1", "fbr_city"],
		as_dict=True,
	) or frappe._dict()
	ntn = clean_ntn(doc.get("tax_id") or sup.tax_id)
	a = _address(doc.get("supplier_address"))
	province = (normalize_province(a.state, a.city) if a else None) or sup.fbr_province
	address = (_addr_text(a) if a else "") or ", ".join(x for x in [sup.fbr_address_line1, sup.fbr_city] if x)
	supplier = frappe._dict(
		name=doc.supplier_name or sup.supplier_name or doc.supplier,
		ntn=ntn,
		address=address or "-",
		province=province or "",
		reg=sup.fbr_registration_type or ("Registered" if ntn else "Unregistered"),
	)
	buyer = frappe._dict(name=company.name, ntn=company.ntn, address=company.address, province=company.province, reg="Registered")

	amounts, rates = item_taxes(doc, skip=("Advance Income Tax",))
	tot = {"value": 0, "st": 0, "further": 0, "extra": 0, "fed": 0, "total": 0}
	lines = []
	for r in doc.get("items") or []:
		tx, rt = amounts.get(r.idx, {}), rates.get(r.idx, {})
		value = abs(flt(r.base_net_amount))
		st = flt(tx.get("Input Tax", 0) + tx.get("Sales Tax", 0) + tx.get("Provincial Sales Tax", 0), 2)
		further, extra, fed = flt(tx.get("Further Tax"), 2), flt(tx.get("Extra Tax"), 2), flt(tx.get("FED"), 2)
		total = value + st + further + extra + fed
		for k, v in (("value", value), ("st", st), ("further", further), ("extra", extra), ("fed", fed), ("total", total)):
			tot[k] += v
		rate = rt.get("Input Tax", rt.get("Sales Tax", rt.get("Provincial Sales Tax", 0)))
		lines.append(
			frappe._dict(
				idx=r.idx,
				item_code=r.item_code,
				item_name=r.item_name,
				hs=cstr(frappe.db.get_value("Item", r.item_code, "customs_tariff_number")),
				uom=map_uom(r.uom) or r.uom or DEFAULT_UOM,
				qty=("%g" % abs(flt(r.qty))),
				price=_m(abs(flt(r.base_net_rate))),
				value=_m(value),
				rate=fmt_rate(rate),
				st=_m(st),
				other=_m(further + extra + fed),
				total=_m(total),
			)
		)
	grand = abs(flt(doc.get("base_rounded_total") or doc.get("base_grand_total")))
	rounding = abs(flt(doc.get("base_rounding_adjustment")))
	note = cint(doc.get("is_return"))
	return frappe._dict(
		mode="purchase",
		c=GRAY,
		title="DEBIT NOTE (PURCHASE RETURN)" if note else "PURCHASE INVOICE",
		seller=supplier,
		buyer=buyer,
		lines=lines,
		has_other=bool(tot["further"] or tot["extra"] or tot["fed"]),
		t={k: _m(v) for k, v in tot.items()},
		raw=tot,
		grand=_m(grand),
		rounding=_m(rounding) if rounding else "",
		discount="",
		currency=company.currency or "PKR",
		in_words=doc.get("base_in_words") or doc.get("in_words") or "",
		irn=cstr(doc.get("fbr_supplier_invoice_no")) if doc.meta.has_field("fbr_supplier_invoice_no") else "",
		qr="",
		logo="",
		status="",
		reported_on="",
		bill_date=formatdate(doc.bill_date) if doc.get("bill_date") else "",
		date=formatdate(doc.posting_date),
		due=formatdate(doc.get("due_date")) if doc.get("due_date") else "",
		ref=doc.get("return_against") or "",
		ref_irn="",
	)
