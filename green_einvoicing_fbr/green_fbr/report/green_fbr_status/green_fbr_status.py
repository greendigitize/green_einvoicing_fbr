import frappe
from frappe import _
from frappe.utils import flt, getdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	data = []
	for dt in [f.document_type] if f.document_type else ["Sales Invoice", "POS Invoice"]:
		if not frappe.db.has_column(dt, "fbr_status"):
			continue
		conds, vals = ["docstatus=1"], {}
		if f.company:
			conds.append("company=%(company)s")
			vals["company"] = f.company
		if f.from_date:
			conds.append("posting_date>=%(from_date)s")
			vals["from_date"] = getdate(f.from_date)
		if f.to_date:
			conds.append("posting_date<=%(to_date)s")
			vals["to_date"] = getdate(f.to_date)
		if f.customer:
			conds.append("customer=%(customer)s")
			vals["customer"] = f.customer
		if f.fbr_status == "Not Sent":
			conds.append("ifnull(fbr_status,'') in ('','Pending')")
		elif f.fbr_status:
			conds.append("fbr_status=%(st)s")
			vals["st"] = f.fbr_status
		if dt == "Sales Invoice":
			conds.append("ifnull(is_consolidated,0)=0")
		tax_id = "tax_id" if frappe.db.has_column(dt, "tax_id") else "'' as tax_id"
		rows = frappe.db.sql(
			f"""select '{dt}' as document_type, name as invoice, posting_date, customer, customer_name, {tax_id},
				is_return, base_net_total, base_total_taxes_and_charges, base_grand_total,
				fbr_status, fbr_invoice_number, fbr_datetime, fbr_error
			from `tab{dt}` where {' and '.join(conds)}""",
			vals,
			as_dict=1,
		)
		for r in rows:
			r.invoice_type = "Debit Note" if r.is_return else "Sale Invoice"
			r.fbr_status = r.fbr_status or "Pending"
		data += rows
	data.sort(key=lambda r: (r.posting_date, r.invoice), reverse=True)
	return get_columns(), data, None, None, get_summary(data)


def get_columns():
	return [
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 95},
		{"fieldname": "document_type", "label": _("Document"), "fieldtype": "Link", "options": "DocType", "width": 110},
		{"fieldname": "invoice", "label": _("Invoice"), "fieldtype": "Dynamic Link", "options": "document_type", "width": 160},
		{"fieldname": "customer_name", "label": _("Customer"), "fieldtype": "Data", "width": 170},
		{"fieldname": "tax_id", "label": _("Buyer NTN/CNIC"), "fieldtype": "Data", "width": 120},
		{"fieldname": "invoice_type", "label": _("Type"), "fieldtype": "Data", "width": 95},
		{"fieldname": "base_net_total", "label": _("Value Excl. Tax"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "base_total_taxes_and_charges", "label": _("Tax"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "base_grand_total", "label": _("Grand Total"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "fbr_status", "label": _("FBR Status"), "fieldtype": "Data", "width": 90},
		{"fieldname": "fbr_invoice_number", "label": _("FBR Invoice No"), "fieldtype": "Data", "width": 210},
		{"fieldname": "fbr_datetime", "label": _("Reported On"), "fieldtype": "Datetime", "width": 150},
		{"fieldname": "fbr_error", "label": _("FBR Message"), "fieldtype": "Data", "width": 260},
	]


def get_summary(data):
	cnt = {"Valid": 0, "Invalid": 0, "Failed": 0, "Pending": 0}
	tax = 0
	for r in data:
		cnt[r.fbr_status if r.fbr_status in cnt else "Pending"] += 1
		if r.fbr_status == "Valid":
			tax += flt(r.base_total_taxes_and_charges) * (-1 if r.is_return else 1)
	return [
		{"value": cnt["Valid"], "label": _("Valid"), "indicator": "Green", "datatype": "Int"},
		{"value": cnt["Invalid"], "label": _("Invalid"), "indicator": "Red", "datatype": "Int"},
		{"value": cnt["Failed"], "label": _("Failed"), "indicator": "Orange", "datatype": "Int"},
		{"value": cnt["Pending"], "label": _("Not Sent"), "indicator": "Blue", "datatype": "Int"},
		{"value": tax, "label": _("Tax Reported to FBR"), "indicator": "Green", "datatype": "Currency"},
	]
