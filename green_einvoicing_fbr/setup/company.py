"""Pakistan tax structure for a blank ERPNext company: accounts, sales / purchase / item tax templates.

Duties and Taxes
 |- FBR Sales Tax (group)
 |    Output Sales Tax 18%, Output Sales Tax 17% (Old Rate), Further Tax 4%, Extra Tax 3%,
 |    Federal Excise Duty (FED), Sales Tax Withheld by Customers,
 |    Input Sales Tax 18%, Input Sales Tax 17% (Old Rate), Sales Tax Withholding Payable
 |- Provincial Sales Tax on Services (group)
 |    Punjab PRA 16%, Sindh SRB 15%, KPK KPRA 15%, Balochistan BRA 15%, Islamabad ICT 15%
 |- Advance Income Tax 236G/236H
"""

import frappe
from frappe.utils import flt

from green_einvoicing_fbr.fbr.utils import normalize_province

G_FBR = "FBR Sales Tax"
G_PROV = "Provincial Sales Tax on Services"

# (account_name, group, rate, fbr_tax_type)
ACCOUNTS = [
	("Output Sales Tax 18%", G_FBR, 18, "Sales Tax"),
	("Output Sales Tax 17% (Old Rate)", G_FBR, 17, "Sales Tax"),
	("Further Tax 4%", G_FBR, 4, "Further Tax"),
	("Extra Tax 3%", G_FBR, 3, "Extra Tax"),
	("Federal Excise Duty (FED)", G_FBR, 0, "FED"),
	("Sales Tax Withheld by Customers", G_FBR, 0, "ST Withheld"),
	("Input Sales Tax 18%", G_FBR, 18, "Input Tax"),
	("Input Sales Tax 17% (Old Rate)", G_FBR, 17, "Input Tax"),
	("Sales Tax Withholding Payable", G_FBR, 20, "ST Withholding Payable"),
	("Punjab Sales Tax on Services (PRA) 16%", G_PROV, 16, "Provincial Sales Tax"),
	("Sindh Sales Tax on Services (SRB) 15%", G_PROV, 15, "Provincial Sales Tax"),
	("KPK Sales Tax on Services (KPRA) 15%", G_PROV, 15, "Provincial Sales Tax"),
	("Balochistan Sales Tax on Services (BRA) 15%", G_PROV, 15, "Provincial Sales Tax"),
	("Islamabad Sales Tax on Services (ICT) 15%", G_PROV, 15, "Provincial Sales Tax"),
	("Advance Income Tax 236G/236H", None, 0, "Advance Income Tax"),
]

# rows: (account_name, rate, description, extra)
SALES_TEMPLATES = [
	("Sales Tax 18%", 1, [("Output Sales Tax 18%", 18, "Sales Tax 18%", {})]),
	(
		"Sales Tax 18% + Further Tax 4% (Unregistered)",
		0,
		[
			("Output Sales Tax 18%", 18, "Sales Tax 18%", {}),
			("Further Tax 4%", 4, "Further Tax 4% (unregistered buyer)", {}),
		],
	),
	("Sales Tax 17% (Old Rate)", 0, [("Output Sales Tax 17% (Old Rate)", 17, "Sales Tax 17%", {})]),
	("Sales Tax Zero Rated 0%", 0, [("Output Sales Tax 18%", 0, "Sales Tax 0% (zero rated)", {})]),
	("Sales Tax Exempt", 0, [("Output Sales Tax 18%", 0, "Exempt", {})]),
	("Punjab Services PRA 16%", 0, [("Punjab Sales Tax on Services (PRA) 16%", 16, "Punjab Sales Tax on Services 16%", {})]),
	("Sindh Services SRB 15%", 0, [("Sindh Sales Tax on Services (SRB) 15%", 15, "Sindh Sales Tax on Services 15%", {})]),
	("KPK Services KPRA 15%", 0, [("KPK Sales Tax on Services (KPRA) 15%", 15, "KPK Sales Tax on Services 15%", {})]),
	("Balochistan Services BRA 15%", 0, [("Balochistan Sales Tax on Services (BRA) 15%", 15, "Balochistan Sales Tax on Services 15%", {})]),
	("Islamabad Services ICT 15%", 0, [("Islamabad Sales Tax on Services (ICT) 15%", 15, "ICT Sales Tax on Services 15%", {})]),
]

PURCHASE_TEMPLATES = [
	("Input Sales Tax 18%", 1, [("Input Sales Tax 18%", 18, "Input Sales Tax 18%", {})]),
	("Input Sales Tax 17% (Old Rate)", 0, [("Input Sales Tax 17% (Old Rate)", 17, "Input Sales Tax 17%", {})]),
	(
		"Input Sales Tax 18% + ST Withholding 1/5",
		0,
		[
			("Input Sales Tax 18%", 18, "Input Sales Tax 18%", {}),
			(
				"Sales Tax Withholding Payable",
				20,
				"Sales Tax withheld 1/5 (withholding agent)",
				{"charge_type": "On Previous Row Amount", "row_id": "1", "add_deduct_tax": "Deduct"},
			),
		],
	),
	("Input Zero Rated / Exempt", 0, [("Input Sales Tax 18%", 0, "Input Sales Tax 0% / Exempt", {})]),
]

# Item Tax Templates override the 18% per item (native ERPNext)
ITEM_TAX_TEMPLATES = [
	("FBR Reduced Rate 5%", 5),
	("FBR Reduced Rate 10%", 10),
	("FBR Zero Rated 0%", 0),
	("FBR Exempt", 0),
]

# v1.0.x names - removed when unused
OLD_ACCOUNTS = ["Output Sales Tax (FBR)", "Further Tax (FBR)", "Extra Tax (FBR)", "FED Payable (FBR)", "Input Sales Tax (FBR)"]
OLD_SALES = ["FBR Sales Tax 18%", "FBR Sales Tax 18% + Further Tax 4%", "FBR Zero Rated 0%", "FBR Exempt"]
OLD_PURCHASE = ["FBR Input Tax 18%"]


def on_company_update(doc, method=None):
	if doc.get("country") != "Pakistan" or frappe.flags.in_install or frappe.flags.green_fbr_setup:
		return
	try:
		frappe.flags.green_fbr_setup = True
		setup_company(doc.name)
	finally:
		frappe.flags.green_fbr_setup = False
	try:
		from green_einvoicing_fbr.fbr.reference import maybe_auto_sync

		maybe_auto_sync(doc.name)
	except Exception:
		frappe.log_error(title="Green FBR: auto sync", message=frappe.get_traceback())


def setup_company(company):
	if not frappe.db.exists("Account", {"company": company}):
		return  # chart of accounts not created yet
	cleanup_old(company)
	root = find_or_create_duties_group(company)
	if not root:
		return
	groups = {
		G_FBR: ensure_group(company, root, G_FBR),
		G_PROV: ensure_group(company, root, G_PROV),
		None: root,
	}
	for name, group, rate, ttype in ACCOUNTS:
		ensure_account(company, groups[group], name, rate, ttype)

	cc = frappe.get_cached_value("Company", company, "cost_center")
	for title, dflt, rows in SALES_TEMPLATES:
		ensure_template("Sales Taxes and Charges Template", company, title, dflt, rows, cc, purchase=False)
	for title, dflt, rows in PURCHASE_TEMPLATES:
		ensure_template("Purchase Taxes and Charges Template", company, title, dflt, rows, cc, purchase=True)
	for title, rate in ITEM_TAX_TEMPLATES:
		ensure_item_tax_template(company, title, rate)
	autofill_province(company)


# ------------------------------------------------------------------ accounts
def _acc(company, account_name):
	return frappe.db.get_value("Account", {"company": company, "account_name": account_name}, "name")


def find_or_create_duties_group(company):
	for filters in (
		{"company": company, "is_group": 1, "account_name": "Duties and Taxes"},
		{"company": company, "is_group": 1, "account_type": "Tax", "root_type": "Liability"},
	):
		name = frappe.db.get_value("Account", filters, "name", order_by="lft asc")
		if name:
			return name
	parent = frappe.db.get_value(
		"Account", {"company": company, "is_group": 1, "account_name": "Current Liabilities"}, "name"
	) or frappe.db.get_value(
		"Account", {"company": company, "is_group": 1, "root_type": "Liability"}, "name", order_by="lft asc"
	)
	if not parent:
		return None
	return ensure_group(company, parent, "Duties and Taxes", account_type="Tax")


def ensure_group(company, parent, account_name, account_type=None):
	existing = _acc(company, account_name)
	if existing:
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": account_name,
			"parent_account": parent,
			"company": company,
			"is_group": 1,
			"account_type": account_type or "Tax",
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def ensure_account(company, parent, account_name, rate, ttype):
	existing = _acc(company, account_name)
	if existing:
		if not frappe.db.get_value("Account", existing, "fbr_tax_type"):
			frappe.db.set_value("Account", existing, "fbr_tax_type", ttype, update_modified=False)
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": account_name,
			"parent_account": parent,
			"company": company,
			"is_group": 0,
			"account_type": "Tax",
			"tax_rate": flt(rate),
			"fbr_tax_type": ttype,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


# ------------------------------------------------------------------ templates
def ensure_template(doctype, company, title, dflt, rows, cost_center, purchase=False):
	if frappe.db.exists(doctype, {"title": title, "company": company}):
		return
	taxes = []
	for acc_name, rate, desc, extra in rows:
		acc = _acc(company, acc_name)
		if not acc:
			return
		row = {"charge_type": "On Net Total", "account_head": acc, "rate": rate, "description": desc}
		if cost_center:
			row["cost_center"] = cost_center
		if purchase:
			row.update({"category": "Total", "add_deduct_tax": "Add"})
		row.update(extra)
		taxes.append(row)
	is_default = 1 if dflt and not frappe.db.exists(doctype, {"company": company, "is_default": 1}) else 0
	frappe.get_doc(
		{"doctype": doctype, "title": title, "company": company, "is_default": is_default, "taxes": taxes}
	).insert(ignore_permissions=True)


def ensure_item_tax_template(company, title, rate):
	if frappe.db.exists("Item Tax Template", {"title": title, "company": company}):
		return
	rows = []
	for acc_name in ("Output Sales Tax 18%", "Input Sales Tax 18%"):
		acc = _acc(company, acc_name)
		if acc:
			rows.append({"tax_type": acc, "tax_rate": rate})
	if rows:
		frappe.get_doc({"doctype": "Item Tax Template", "title": title, "company": company, "taxes": rows}).insert(
			ignore_permissions=True
		)


# ------------------------------------------------------------------ v1.0 cleanup
def _try_delete(doctype, name):
	frappe.db.savepoint("green_fbr_cleanup")
	try:
		frappe.delete_doc(doctype, name, ignore_permissions=True)
		return True
	except Exception:
		frappe.db.rollback(save_point="green_fbr_cleanup")
		frappe.clear_messages()
		return False


def cleanup_old(company):
	for dt, titles, used_in in (
		("Sales Taxes and Charges Template", OLD_SALES, ["Sales Invoice", "POS Invoice", "Sales Order", "Quotation", "Delivery Note"]),
		("Purchase Taxes and Charges Template", OLD_PURCHASE, ["Purchase Invoice", "Purchase Order", "Purchase Receipt"]),
	):
		for t in titles:
			name = frappe.db.get_value(dt, {"title": t, "company": company}, "name")
			if not name:
				continue
			if any(frappe.db.exists(u, {"taxes_and_charges": name}) for u in used_in if frappe.db.has_column(u, "taxes_and_charges")):
				continue
			_try_delete(dt, name)
	for a in OLD_ACCOUNTS:
		name = _acc(company, a)
		if not name or frappe.db.exists("GL Entry", {"account": name}):
			continue
		used = False
		for child in ("Sales Taxes and Charges", "Purchase Taxes and Charges"):
			if frappe.db.exists(child, {"account_head": name}):
				used = True
		if not used:
			_try_delete("Account", name)


def autofill_province(company):
	if frappe.db.get_value("Company", company, "fbr_province"):
		return
	try:
		from frappe.contacts.doctype.address.address import get_company_address

		ca = get_company_address(company)
		if ca and ca.company_address:
			a = frappe.get_doc("Address", ca.company_address)
			p = normalize_province(a.state, a.city)
			if p:
				frappe.db.set_value("Company", company, "fbr_province", p, update_modified=False)
	except Exception:
		pass
