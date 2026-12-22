"""FBR reference data: UOM, Sale Types, HS Codes, buyer registration - fetched live and cached in native places."""

import json

import frappe
from frappe import _
from frappe.utils import cint, cstr, now_datetime

from green_einvoicing_fbr.fbr.api import (
	get_company_conf,
	get_reference,
	pick,
	pick_token_company,
	post_reference,
	require_token,
)
from green_einvoicing_fbr.fbr.utils import guess_fbr_uom

REG_CACHE_SECONDS = 24 * 3600


def _only_admin():
	if "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only System Manager can do this."), frappe.PermissionError)


# ---------------------------------------------------------------- connection
@frappe.whitelist()
def test_connection(company):
	_only_admin()
	conf = get_company_conf(company)
	if conf.offline:
		return {"ok": 1, "message": _("Offline Test mode: FBR is simulated inside the app. Nothing is sent to FBR.")}
	require_token(conf)
	try:
		code, resp = get_reference(conf, "pdi/v1/provinces", timeout=30)
	except Exception as e:
		return _remember_conn(conf, {"ok": 0, "message": _("Could not reach FBR: {0}").format(cstr(e)[:300])})
	if code == 200 and isinstance(resp, list):
		return _remember_conn(conf, {"ok": 1, "message": _("Connected to FBR ({0}). Token is working.").format(conf.env)})
	if code == 401:
		return _remember_conn(
			conf, {"ok": 0, "message": _("401 Unauthorized: token is wrong/expired, or this server IP is not whitelisted in IRIS.")}
		)
	return _remember_conn(conf, {"ok": 0, "message": _("FBR replied HTTP {0}: {1}").format(code, cstr(resp)[:300])})


def _remember_conn(conf, res):
	frappe.db.set_default(
		f"green_fbr_conn_{conf.company}",
		json.dumps({"ok": res["ok"], "message": res["message"], "key": _token_key(conf), "at": cstr(now_datetime())[:16]}),
	)
	frappe.db.commit()
	return res


@frappe.whitelist()
def get_stage(company):
	"""One-line status for the strip at the top of Company > Green FBR Compliance."""
	if "System Manager" not in frappe.get_roles():
		return {}
	conf = get_company_conf(company)
	doc = conf.doc
	if doc.get("country") != "Pakistan":
		return {}
	if not cint(doc.get("fbr_enabled")):
		return {"color": "gray", "text": _("FBR Digital Invoicing is off for this company. Tick <b>Enable FBR Digital Invoicing</b> to start.")}
	missing = [
		lbl
		for f, lbl in (
			("fbr_ntn_cnic", _("NTN / CNIC")),
			("fbr_strn", _("STRN")),
			("fbr_address_line1", _("Address")),
			("fbr_city", _("City")),
			("fbr_province", _("Province")),
		)
		if not doc.get(f)
	]
	if missing:
		return {"color": "orange", "text": _("Seller details missing: <b>{0}</b>. Complete them below before sending invoices.").format(", ".join(missing))}
	if conf.offline:
		return {
			"color": "red",
			"text": _("<b>Offline Test</b> mode - invoices are simulated and <b>NOT reported to FBR</b>. Switch Environment to Sandbox / Production before going live."),
		}
	if not conf.token:
		return {
			"color": "orange",
			"text": _("FBR <b>{0}</b> token is not set - invoices stay <b>Pending</b>. Paste the token from IRIS, or choose <b>Offline Test</b> to test without IRIS.").format(conf.env),
		}
	sync = frappe.db.get_default(f"green_fbr_ref_{company}")
	synced = sync == _token_key(conf)
	tail = (" &middot; " + _("FBR lists (UOM, sale types, HS codes) synced")) if synced else (" &middot; " + _("FBR lists not synced yet (fetched automatically after Save, or use FBR Sync Reference Data)"))
	conn = {}
	try:
		conn = json.loads(frappe.db.get_default(f"green_fbr_conn_{company}") or "{}")
	except Exception:
		conn = {}
	if conn.get("key") != _token_key(conf):
		return {
			"color": "blue",
			"text": _("FBR <b>{0}</b> token saved. Run <b>Green FBR Compliance &gt; FBR Test Connection</b> to check the link.").format(conf.env) + tail,
		}
	if not conn.get("ok"):
		return {
			"color": "red",
			"text": _("Last connection to FBR <b>{0}</b> failed ({1}): {2}").format(conf.env, conn.get("at"), frappe.utils.escape_html(conn.get("message") or "")),
		}
	if conf.env == "Production":
		return {"color": "green", "text": _("FBR <b>Production</b> is active for this company (checked {0}).").format(conn.get("at")) + tail}
	return {
		"color": "blue",
		"text": _("Connected to FBR <b>Sandbox</b> (checked {0}). Pass the IRIS sandbox scenarios, then switch to Production.").format(conn.get("at")) + tail,
	}


# ---------------------------------------------------------------- sync
@frappe.whitelist()
def sync_reference_data(company):
	_only_admin()
	out = _sync(company)
	conf = get_company_conf(company)
	if not conf.offline and conf.token:
		frappe.db.set_default(f"green_fbr_ref_{company}", _token_key(conf))
	return out


def _sync(company):
	conf = get_company_conf(company)
	require_token(conf)
	out = {"uom": 0, "sale_types": 0}
	if conf.offline:
		from green_einvoicing_fbr.setup.install import seed_reference

		seed_reference()
		automap_uoms()
		return {"uom": frappe.db.count("FBR UOM"), "sale_types": frappe.db.count("FBR Sale Type"), "offline": 1}

	code, data = get_reference(conf, "pdi/v1/provinces")
	if code == 200 and isinstance(data, list):
		names = [cstr(pick(r, "stateProvinceDesc", "description")).strip() for r in data]
		names = [n for n in names if n]
		if names:
			frappe.db.set_default("green_fbr_provinces", json.dumps(names))
			out["provinces"] = len(names)

	code, data = get_reference(conf, "pdi/v1/uom")
	if code == 200 and isinstance(data, list):
		for row in data:
			desc = cstr(pick(row, "description")).strip()
			if not desc:
				continue
			upsert("FBR UOM", desc, {"uom_description": desc, "fbr_id": pick(row, "uom_id", "uoM_ID") or 0})
			out["uom"] += 1

	code, data = get_reference(conf, "pdi/v1/transtypecode")
	if code == 200 and isinstance(data, list):
		from green_einvoicing_fbr.fbr.payload import auto_scenario

		for row in data:
			desc = cstr(pick(row, "transactionDesc", "transactioN_DESC", "description")).strip()
			if not desc:
				continue
			upsert(
				"FBR Sale Type",
				desc,
				{
					"sale_type": desc,
					"fbr_id": pick(row, "transactionTypeId", "transactioN_TYPE_ID") or 0,
					"scenario_id": auto_scenario(desc, True),
				},
			)
			out["sale_types"] += 1

	automap_uoms()
	frappe.db.commit()
	frappe.enqueue(
		"green_einvoicing_fbr.fbr.reference.sync_hs_codes",
		queue="long",
		timeout=3600,
		company=company,
	)
	return out


def _token_key(conf):
	import hashlib

	return hashlib.sha256(f"{conf.env}:{conf.token}".encode()).hexdigest()[:16]


def maybe_auto_sync(company):
	"""Company saved: when a (new) Sandbox / Production token is present, fetch the FBR lists automatically
	(provinces, UOM, sale types, then all HS codes into Customs Tariff Number) in the background."""
	conf = get_company_conf(company)
	if conf.offline or not conf.token or not cint(conf.doc.get("fbr_enabled")):
		return
	key = f"green_fbr_ref_{company}"
	if frappe.db.get_default(key) == _token_key(conf):
		return
	frappe.enqueue(
		"green_einvoicing_fbr.fbr.reference.auto_sync",
		queue="long",
		timeout=3600,
		enqueue_after_commit=True,
		company=company,
	)


def auto_sync(company):
	try:
		_sync(company)
		conf = get_company_conf(company)
		frappe.db.set_default(f"green_fbr_ref_{company}", _token_key(conf))
		frappe.db.commit()
	except Exception:
		frappe.log_error(title=f"Green FBR: auto sync {company}", message=frappe.get_traceback())


def weekly_sync():
	"""Keep HS codes / UOM / sale types fresh once a week for every company with a live token."""
	for c in frappe.get_all("Company", filters={"country": "Pakistan", "fbr_enabled": 1}, pluck="name"):
		conf = get_company_conf(c)
		if conf.offline or not conf.token:
			continue
		auto_sync(c)


def upsert(doctype, name, values):
	if frappe.db.exists(doctype, name):
		frappe.db.set_value(doctype, name, values, update_modified=False)
	else:
		doc = frappe.get_doc(dict(doctype=doctype, **values))
		doc.insert(ignore_permissions=True, ignore_if_duplicate=True)


def sync_hs_codes(company):
	"""Background: add missing HS codes into native Customs Tariff Number."""
	conf = get_company_conf(company)
	if not conf.token:
		return
	code, data = get_reference(conf, "pdi/v1/itemdesccode", timeout=300)
	if code != 200 or not isinstance(data, list):
		return
	existing = set(frappe.get_all("Customs Tariff Number", pluck="name"))
	n = 0
	for row in data:
		hs = cstr(pick(row, "hS_CODE", "hsCode", "code")).strip()
		if not hs or hs in existing:
			continue
		desc = cstr(pick(row, "description")).strip() or hs
		try:
			frappe.get_doc(
				{"doctype": "Customs Tariff Number", "tariff_number": hs, "description": desc[:1000]}
			).insert(ignore_permissions=True, ignore_if_duplicate=True)
			existing.add(hs)
			n += 1
		except Exception:
			continue
		if n % 500 == 0:
			frappe.db.commit()
	frappe.db.commit()


# ---------------------------------------------------------------- UOM
def automap_uoms():
	for u in frappe.get_all("UOM", fields=["name", "fbr_uom"]):
		if not u.fbr_uom:
			g = guess_fbr_uom(u.name)
			if g:
				frappe.db.set_value("UOM", u.name, "fbr_uom", g, update_modified=False)


def uom_validate(doc, method=None):
	if not doc.get("fbr_uom"):
		g = guess_fbr_uom(doc.uom_name or doc.name)
		if g:
			doc.fbr_uom = g


def get_hs_uom(hs, conf=None, allow_remote=False, memo=None):
	"""FBR UOM allowed for an HS code. Cached on Customs Tariff Number.fbr_uom, fetched live once."""
	if not hs:
		return None
	if memo is not None and hs in memo:
		return memo[hs]
	val = frappe.db.get_value("Customs Tariff Number", hs, "fbr_uom")
	if not val and allow_remote and conf and conf.token and not conf.get("offline"):
		key = f"green_fbr_hsuom::{hs}"
		if not frappe.cache().get_value(key):
			frappe.cache().set_value(key, 1, expires_in_sec=6 * 3600)
			try:
				code, data = get_reference(conf, "pdi/v2/HS_UOM", {"hs_code": hs, "annexure_id": 3}, timeout=20)
				if code == 200 and isinstance(data, list) and data:
					desc = cstr(pick(data[0], "description")).strip()
					if desc:
						if not frappe.db.exists("FBR UOM", desc):
							upsert("FBR UOM", desc, {"uom_description": desc, "fbr_id": pick(data[0], "uoM_ID") or 0})
						if frappe.db.exists("Customs Tariff Number", hs):
							frappe.db.set_value("Customs Tariff Number", hs, "fbr_uom", desc, update_modified=False)
						else:
							frappe.get_doc(
								{"doctype": "Customs Tariff Number", "tariff_number": hs, "description": hs, "fbr_uom": desc}
							).insert(ignore_permissions=True, ignore_if_duplicate=True)
						val = desc
			except Exception:
				val = None
	if memo is not None:
		memo[hs] = val
	return val


# ---------------------------------------------------------------- buyer registration
def live_registration(ntn, customer=None, conf=None, force=False):
	"""Registered / Unregistered from FBR (Get_Reg_Type), cached 24h; writes Customer.fbr_registration_type."""
	if not ntn:
		return None
	key = f"green_fbr_reg::{ntn}"
	if not force:
		cached = frappe.cache().get_value(key)
		if cached:
			return cached
	if conf and conf.get("offline"):
		return None
	conf = conf if (conf and conf.token) else pick_token_company()
	if not conf:
		return None
	try:
		code, resp = post_reference(conf, "dist/v1/Get_Reg_Type", {"Registration_No": ntn})
	except Exception:
		return None
	if code != 200 or not isinstance(resp, dict):
		return None
	text = cstr(pick(resp, "REGISTRATION_TYPE", "registrationType", "regType", "status")).lower()
	if not text:
		return None
	reg = "Unregistered" if "unreg" in text else ("Registered" if "reg" in text else None)
	if not reg:
		return None
	frappe.cache().set_value(key, reg, expires_in_sec=REG_CACHE_SECONDS)
	if customer and frappe.db.get_value("Customer", customer, "fbr_registration_type") != reg:
		frappe.db.set_value("Customer", customer, "fbr_registration_type", reg, update_modified=False)
	return reg


@frappe.whitelist()
def check_customer_registration(customer):
	frappe.has_permission("Customer", "write", customer, throw=True)
	from green_einvoicing_fbr.fbr.utils import clean_ntn

	ntn = clean_ntn(frappe.db.get_value("Customer", customer, "tax_id"))
	if not ntn:
		frappe.throw(_("Set Tax ID (NTN / CNIC) on the Customer first."))
	if not pick_token_company():
		frappe.throw(_("No Pakistan company has an FBR token yet (Company > Green FBR Compliance)."))
	reg = live_registration(ntn, customer, force=True)
	if not reg:
		frappe.throw(_("FBR did not return a registration status for {0}.").format(ntn))
	return reg


@frappe.whitelist()
def has_fbr_company():
	return bool(frappe.db.exists("Company", {"country": "Pakistan", "fbr_enabled": 1}))
