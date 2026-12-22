"""Thin client for the FBR / PRAL Digital Invoicing API (Technical Specification v1.12)."""

import frappe
import requests
from frappe import _

BASE = "https://gw.fbr.gov.pk"
TIMEOUT = 45


def get_company_conf(company):
	doc = frappe.get_doc("Company", company)
	env = doc.get("fbr_environment") or "Sandbox"
	field = "fbr_production_token" if env == "Production" else "fbr_sandbox_token"
	token = ""
	try:
		token = doc.get_password(field, raise_exception=False) or ""
	except Exception:
		token = ""
	offline = env == "Offline Test"
	if offline:
		token = "offline-test"
	return frappe._dict(
		company=company, env=env, sandbox=(env != "Production"), offline=offline, token=token.strip(), doc=doc
	)


def require_token(conf):
	if not conf.token:
		frappe.throw(
			_("FBR {0} token is not set. Open Company > Green FBR Compliance and paste the token from IRIS.").format(conf.env),
			title=_("Green FBR"),
		)


def _headers(token):
	return {
		"Authorization": f"Bearer {token}",
		"Content-Type": "application/json",
		"Accept": "application/json",
	}


def _json(r):
	try:
		return r.json()
	except Exception:
		return {"raw": (r.text or "")[:2000]}


def post_invoice(conf, payload, validate_only=False):
	if conf.get("offline"):
		from green_einvoicing_fbr.fbr.offline import simulate

		return simulate(payload, validate_only=validate_only)
	ep = "validateinvoicedata" if validate_only else "postinvoicedata"
	if conf.sandbox:
		ep += "_sb"
	r = requests.post(f"{BASE}/di_data/v1/di/{ep}", json=payload, headers=_headers(conf.token), timeout=TIMEOUT)
	return r.status_code, _json(r)


def get_reference(conf, path, params=None, timeout=None):
	if conf.get("offline"):
		return 0, None
	r = requests.get(f"{BASE}/{path}", params=params, headers=_headers(conf.token), timeout=timeout or TIMEOUT * 2)
	return r.status_code, _json(r)


def post_reference(conf, path, body):
	if conf.get("offline"):
		return 0, None
	r = requests.post(f"{BASE}/{path}", json=body, headers=_headers(conf.token), timeout=TIMEOUT)
	return r.status_code, _json(r)


def pick(row, *names):
	"""Case/underscore-insensitive key lookup (FBR uses keys like 'transactioN_DESC')."""
	if not isinstance(row, dict):
		return None
	norm = {str(k).lower().replace("_", "").replace(" ", ""): v for k, v in row.items()}
	for n in names:
		v = norm.get(n.lower().replace("_", "").replace(" ", ""))
		if v not in (None, ""):
			return v
	return None


def pick_token_company():
	"""Any Pakistan company with FBR enabled and a token (production preferred)."""
	for c in frappe.get_all("Company", filters={"country": "Pakistan"}, pluck="name"):
		conf = get_company_conf(c)
		if conf.doc.get("fbr_enabled") and conf.token and not conf.offline:
			return conf
	return None
