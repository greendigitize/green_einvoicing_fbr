"""Keep Green FBR fields and native ERPNext data in sync (native stays the source of truth)."""

import frappe
from frappe import _
from frappe.utils import cstr

from green_einvoicing_fbr.fbr.utils import clean_ntn, normalize_province

PARTY = ("Customer", "Supplier")
ALL = ("Customer", "Supplier", "Company")


def _mirror(doc, native, mirror):
	if not (doc.meta.has_field(native) and doc.meta.has_field(mirror)):
		return
	nat, mir = doc.get(native), doc.get(mirror)
	if doc.is_new():
		if mir and not nat:
			doc.set(native, mir)
		else:
			doc.set(mirror, nat)
		return
	if doc.has_value_changed(mirror) and not doc.has_value_changed(native):
		doc.set(native, mir)
	else:
		doc.set(mirror, nat)


def sync_item(doc, method=None):
	_mirror(doc, "customs_tariff_number", "fbr_hs_code")


# ------------------------------------------------------------------ party
def _fbr_active():
	return bool(frappe.db.exists("Company", {"country": "Pakistan", "fbr_enabled": 1}))


def is_registered(doc):
	reg = doc.get("fbr_registration_type")
	if reg:
		return reg == "Registered"
	return bool(clean_ntn(doc.get("fbr_ntn_cnic") or doc.get("tax_id")))


def _primary_address(doc):
	if doc.get("fbr_address") and frappe.db.exists("Address", doc.fbr_address):
		return doc.fbr_address
	if doc.is_new():
		return None
	if doc.doctype == "Company":
		try:
			from frappe.contacts.doctype.address.address import get_company_address

			ca = get_company_address(doc.name)
			return ca.company_address if ca else None
		except Exception:
			return None
	try:
		from frappe.contacts.doctype.address.address import get_default_address

		return get_default_address(doc.doctype, doc.name)
	except Exception:
		return None


def sync_party(doc, method=None):
	"""validate: NTN <-> Tax ID mirror, pull address into tab, check registered-buyer rules."""
	_mirror(doc, "tax_id", "fbr_ntn_cnic")
	if not doc.meta.has_field("fbr_address_line1"):
		return
	addr = _primary_address(doc)
	if addr and not (doc.fbr_address_line1 or doc.fbr_city or doc.fbr_province):
		a = frappe.db.get_value("Address", addr, ["address_line1", "city", "state"], as_dict=True) or {}
		doc.fbr_address_line1 = a.get("address_line1")
		doc.fbr_city = a.get("city")
		doc.fbr_province = normalize_province(a.get("state"), a.get("city"))
		doc.fbr_address = addr
	if doc.doctype != "Customer":
		return  # Company: required on the form (JS) + checked on submit. Supplier: optional (purchases are not sent to FBR)
	if _fbr_active() and is_registered(doc):
		missing = []
		if len(clean_ntn(doc.fbr_ntn_cnic)) not in (7, 9, 13):
			missing.append(_("NTN / CNIC (7, 9 or 13 digits)"))
		if not cstr(doc.get("fbr_strn")).strip():
			missing.append(_("STRN"))
		if not doc.get("fbr_province"):
			missing.append(_("Province"))
		if not cstr(doc.get("fbr_address_line1")).strip():
			missing.append(_("Address Line"))
		if missing:
			frappe.throw(
				_("Registered {0} needs in Green FBR tab:").format(_(doc.doctype))
				+ "<br>"
				+ "<br>".join("&bull; " + m for m in missing),
				title=_("Green FBR"),
			)


def party_on_update(doc, method=None):
	"""Create / update the native Address from the Green FBR address fields."""
	if not doc.meta.has_field("fbr_address_line1") or frappe.flags.green_fbr_addr:
		return
	if doc.doctype == "Company" and doc.get("country") != "Pakistan":
		return
	line, city, prov = cstr(doc.fbr_address_line1).strip(), cstr(doc.fbr_city).strip(), doc.fbr_province
	if not line:
		return
	frappe.flags.green_fbr_addr = True
	try:
		addr = _primary_address(doc)
		if addr:
			a = frappe.get_doc("Address", addr)
			changed = False
			for f, v in (("address_line1", line), ("city", city or a.city), ("state", prov or a.state)):
				if v and a.get(f) != v:
					a.set(f, v)
					changed = True
			if changed:
				a.save(ignore_permissions=True)
		else:
			a = frappe.get_doc(
				{
					"doctype": "Address",
					"address_title": doc.name,
					"address_type": "Billing",
					"address_line1": line,
					"city": city or prov or "N/A",
					"state": prov,
					"country": "Pakistan",
					"is_primary_address": 1,
					"is_shipping_address": 1 if doc.doctype == "Customer" else 0,
					"is_your_company_address": 1 if doc.doctype == "Company" else 0,
					"links": [{"link_doctype": doc.doctype, "link_name": doc.name}],
				}
			).insert(ignore_permissions=True)
		values = {"fbr_address": a.name}
		pf = {"Customer": "customer_primary_address", "Supplier": "supplier_primary_address"}.get(doc.doctype)
		if pf and doc.meta.has_field(pf) and doc.get(pf) in (None, "", a.name):
			values[pf] = a.name
			if doc.meta.has_field("primary_address"):
				try:
					from frappe.contacts.doctype.address.address import get_address_display

					values["primary_address"] = get_address_display(a.as_dict())
				except Exception:
					pass
		frappe.db.set_value(doc.doctype, doc.name, values, update_modified=False)
		for k, v in values.items():
			doc.set(k, v)  # so the saved form shows it at once
	finally:
		frappe.flags.green_fbr_addr = False


def address_on_update(doc, method=None):
	"""Native Address edited directly -> refresh the Green FBR tab of linked Customer / Supplier."""
	if frappe.flags.green_fbr_addr:
		return
	for l in doc.get("links") or []:
		if l.link_doctype not in ALL or not frappe.db.has_column(l.link_doctype, "fbr_address_line1"):
			continue
		cur = frappe.db.get_value(l.link_doctype, l.link_name, "fbr_address")
		if cur and cur != doc.name:
			continue
		primary = doc.is_your_company_address if l.link_doctype == "Company" else doc.is_primary_address
		if not cur and not primary:
			continue
		frappe.db.set_value(
			l.link_doctype,
			l.link_name,
			{
				"fbr_address": doc.name,
				"fbr_address_line1": doc.address_line1,
				"fbr_city": doc.city,
				"fbr_province": normalize_province(doc.state, doc.city),
			},
			update_modified=False,
		)


def backfill():
	for dt, native, mirror in (
		("Item", "customs_tariff_number", "fbr_hs_code"),
		("Customer", "tax_id", "fbr_ntn_cnic"),
		("Supplier", "tax_id", "fbr_ntn_cnic"),
		("Company", "tax_id", "fbr_ntn_cnic"),
	):
		if frappe.db.has_column(dt, mirror) and frappe.db.has_column(dt, native):
			frappe.db.sql(
				f"update `tab{dt}` set `{mirror}`=`{native}` where ifnull(`{native}`,'')!='' and ifnull(`{mirror}`,'')=''"
			)
	# pull primary addresses into the Green FBR address section
	for dt in ALL:
		if not frappe.db.has_column(dt, "fbr_address_line1"):
			continue
		flag = "a.is_your_company_address=1" if dt == "Company" else "a.is_primary_address=1"
		for row in frappe.db.sql(
			f"""select p.name, a.name addr, a.address_line1, a.city, a.state
			from `tab{dt}` p
			join `tabDynamic Link` dl on dl.link_doctype=%s and dl.link_name=p.name and dl.parenttype='Address'
			join `tabAddress` a on a.name=dl.parent and {flag}
			where ifnull(p.fbr_address_line1,'')='' and ifnull(p.fbr_address,'')=''""",
			dt,
			as_dict=1,
		):
			frappe.db.set_value(
				dt,
				row.name,
				{
					"fbr_address": row.addr,
					"fbr_address_line1": row.address_line1,
					"fbr_city": row.city,
					"fbr_province": normalize_province(row.state, row.city),
				},
				update_modified=False,
			)
