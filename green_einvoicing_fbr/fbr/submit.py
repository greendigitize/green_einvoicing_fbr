"""Submit hooks + whitelisted actions (Send / Validate / JSON / bulk send)."""

import json

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate, now_datetime

from green_einvoicing_fbr.fbr.api import get_company_conf, post_invoice, require_token
from green_einvoicing_fbr.fbr.payload import build_payload, get_seller, is_note
from green_einvoicing_fbr.fbr.utils import fbr_enabled, get_company_flags

DOCTYPES = ("Sales Invoice", "POS Invoice")


def applicable(doc):
	if doc.doctype not in DOCTYPES:
		return False
	# consolidated invoice made at POS Closing: its POS Invoices are already reported
	if doc.doctype == "Sales Invoice" and cint(doc.get("is_consolidated")):
		return False
	return fbr_enabled(doc.company)


# ------------------------------------------------------------------ hooks
def before_submit(doc, method=None):
	if not applicable(doc):
		return
	validate_for_fbr(doc)
	if doc.get("fbr_status") != "Valid":
		doc.fbr_status = "Pending"


def validate_for_fbr(doc):
	errs = []
	seller = get_seller(doc.company)
	if len(seller.ntn or "") not in (7, 9, 13):
		errs.append(_("Seller NTN/CNIC (7, 9 or 13 digits) - Company > Green FBR Compliance > Seller Details"))
	if not seller.province:
		errs.append(_("Seller province - Company > Green FBR Compliance > Seller Address"))
	if not seller.address:
		errs.append(_("Seller address - Company > Green FBR Compliance > Seller Address"))
	missing = sorted({r.item_code for r in doc.items if not frappe.db.get_value("Item", r.item_code, "customs_tariff_number")})
	if missing:
		errs.append(_("HS Code (Item > Green FBR Item > HS Code (PCT)) for: {0}").format(", ".join(missing)))
	from green_einvoicing_fbr.fbr.payload import get_buyer

	buyer = get_buyer(doc, seller, allow_remote=False)
	if buyer.reg == "Registered":
		if len(buyer.ntn or "") not in (7, 9, 13):
			errs.append(_("Registered buyer needs NTN/CNIC (7, 9 or 13 digits) - Customer > Green FBR Customer"))
		if buyer.province_source == "seller":
			errs.append(_("Registered buyer needs a Province - Customer > Green FBR Customer > FBR Address"))
		if not buyer.address or buyer.address == "N/A":
			errs.append(_("Registered buyer needs an Address - Customer > Green FBR Customer > FBR Address"))
	if is_note(doc):
		if not doc.get("return_against"):
			errs.append(_("Debit Note needs the original invoice (Return Against)"))
		elif not frappe.db.get_value(doc.doctype, doc.return_against, "fbr_invoice_number"):
			errs.append(_("Original invoice {0} has no FBR Invoice No yet - send it to FBR first").format(doc.return_against))
	if errs:
		frappe.throw(
			_("Please complete FBR data:") + "<br>" + "<br>".join("&bull; " + e for e in errs),
			title=_("Green FBR"),
		)


def on_submit(doc, method=None):
	if not applicable(doc) or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	flags = get_company_flags(doc.company)
	if (flags.fbr_submission or "Automatic") != "Automatic":
		return
	conf = get_company_conf(doc.company)
	if not conf.token:
		msg = _("Not sent: FBR {0} token is not set (Company > Green FBR Compliance). Use Environment = Offline Test to test without IRIS.").format(conf.env)
		doc.db_set("fbr_error", msg, update_modified=False)
		frappe.msgprint(msg, title=_("Green FBR"), indicator="orange")
		return
	dt, dn, user = doc.doctype, doc.name, frappe.session.user

	def _cb():
		_auto_send(dt, dn, user)

	ac = getattr(frappe.db, "after_commit", None)
	if ac is not None and hasattr(ac, "add"):
		ac.add(_cb)
	else:
		frappe.enqueue(
			"green_einvoicing_fbr.fbr.submit.auto_send_job",
			doctype=dt,
			name=dn,
			user=user,
			enqueue_after_commit=True,
		)


def auto_send_job(doctype, name, user=None):
	_auto_send(doctype, name, user)


def _auto_send(doctype, name, user=None):
	try:
		res = send_invoice(doctype, name)
		frappe.db.commit()
		if res.get("status") != "Valid" and user:
			frappe.publish_realtime(
				"msgprint",
				{
					"title": _("FBR: {0}").format(res.get("status")),
					"message": f"{name}<br>{frappe.utils.escape_html(cstr(res.get('error')))}",
					"indicator": "red",
				},
				user=user,
			)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Green FBR auto send {name}", message=frappe.get_traceback())


def before_cancel(doc, method=None):
	if doc.doctype in DOCTYPES and doc.get("fbr_status") == "Valid":
		frappe.msgprint(
			_("{0} is already reported to FBR ({1}). Also cancel / adjust it in IRIS (allowed within 72 hours) or issue a Debit Note.").format(
				doc.name, doc.get("fbr_invoice_number")
			),
			title=_("Green FBR"),
			indicator="orange",
		)


# ------------------------------------------------------------------ core send
def parse_response(code, resp):
	if code == 401:
		return "Failed", None, _("401 Unauthorized - check FBR token / server IP whitelisting in IRIS")
	if not isinstance(resp, dict):
		return "Failed", None, f"HTTP {code}: {cstr(resp)[:500]}"
	vr = resp.get("validationResponse") or {}
	sc = cstr(vr.get("statusCode") or vr.get("statuscode"))
	irn = cstr(resp.get("invoiceNumber")).strip() or None
	errors = []
	if vr.get("error"):
		errors.append(f"[{cstr(vr.get('errorCode'))}] {vr.get('error')}")
	for st in vr.get("invoiceStatuses") or []:
		if isinstance(st, dict) and st.get("error"):
			errors.append(f"Item {cstr(st.get('itemSNo'))}: [{cstr(st.get('errorCode'))}] {st.get('error')}")
	if sc == "00":
		return "Valid", irn, ""
	if sc == "01" or cstr(vr.get("status")).lower() == "invalid":
		return "Invalid", None, "\n".join(errors) or "Invalid"
	return "Failed", None, "\n".join(errors) or f"HTTP {code}: {json.dumps(resp, default=str)[:500]}"


def send_invoice(doctype, name):
	if doctype not in DOCTYPES:
		frappe.throw(_("Not supported"))
	frappe.db.sql(f"select name from `tab{doctype}` where name=%s for update", name)
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus != 1:
		frappe.throw(_("Submit the invoice first."))
	conf = get_company_conf(doc.company)
	irn_now = cstr(doc.get("fbr_invoice_number"))
	if irn_now.startswith("TEST") and not conf.offline:
		irn_now = ""  # simulated number - must be sent to the real FBR now
	elif irn_now or doc.get("fbr_status") == "Valid":
		return {"status": "Valid", "invoice_number": irn_now, "already": 1}

	require_token(conf)
	payload = build_payload(doc, conf=conf, allow_remote=True)
	try:
		code, resp = post_invoice(conf, payload)
	except Exception as e:
		code, resp = 0, {"connection_error": cstr(e)[:500]}
		status, irn, err = "Failed", None, _("Connection error: {0}").format(cstr(e)[:400])
	else:
		status, irn, err = parse_response(code, resp)

	values = {
		"fbr_status": status,
		"fbr_error": err,
		"fbr_response": json.dumps(
			{"environment": conf.env, "http": code, "request": payload, "response": resp},
			indent=1,
			ensure_ascii=False,
			default=str,
		),
	}
	if status == "Valid":
		values.update(fbr_invoice_number=irn, fbr_datetime=now_datetime())
	if payload.get("scenarioId") and not doc.get("fbr_scenario_id"):
		values["fbr_scenario_id"] = payload["scenarioId"]
	doc.db_set(values, update_modified=False)
	doc.add_comment("Info", _("FBR ({0}): {1} {2}").format(conf.env, status, irn or err or ""))
	return {"status": status, "invoice_number": irn, "error": err}


# ------------------------------------------------------------------ whitelisted
@frappe.whitelist()
def get_company_info(company):
	f = get_company_flags(company)
	enabled = bool(f and f.country == "Pakistan" and cint(f.fbr_enabled))
	return {
		"enabled": enabled,
		"sandbox": (f.fbr_environment or "Sandbox") != "Production" if enabled else False,
		"auto": (f.fbr_submission or "Automatic") == "Automatic" if enabled else False,
		"has_token": bool(get_company_conf(company).token) if enabled else False,
		"offline": (f.fbr_environment == "Offline Test") if enabled else False,
	}


@frappe.whitelist()
def send_to_fbr(doctype, name):
	frappe.has_permission(doctype, "submit", name, throw=True)
	res = send_invoice(doctype, name)
	frappe.db.commit()
	return res


@frappe.whitelist()
def validate_with_fbr(doctype, name):
	frappe.has_permission(doctype, "read", name, throw=True)
	doc = frappe.get_doc(doctype, name)
	conf = get_company_conf(doc.company)
	require_token(conf)
	payload = build_payload(doc, conf=conf, allow_remote=True)
	try:
		code, resp = post_invoice(conf, payload, validate_only=True)
	except Exception as e:
		return {"status": "Failed", "error": cstr(e)[:400], "payload": payload}
	status, _irn, err = parse_response(code, resp)
	return {"status": status, "error": err, "payload": payload, "response": resp}


@frappe.whitelist()
def get_fbr_payload(doctype, name):
	frappe.has_permission(doctype, "read", name, throw=True)
	doc = frappe.get_doc(doctype, name)
	return build_payload(doc, conf=get_company_conf(doc.company), allow_remote=False)


@frappe.whitelist()
def send_pending(company, from_date=None, to_date=None):
	if not set(frappe.get_roles()) & {"System Manager", "Accounts Manager"}:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	require_token(get_company_conf(company))
	counts = {"Valid": 0, "Invalid": 0, "Failed": 0}
	for dt in DOCTYPES:
		if not frappe.db.has_column(dt, "fbr_status"):
			continue
		filters = {"company": company, "docstatus": 1, "fbr_status": ["!=", "Valid"]}
		if dt == "Sales Invoice":
			filters["is_consolidated"] = 0
		if from_date and to_date:
			filters["posting_date"] = ["between", [getdate(from_date), getdate(to_date)]]
		names = frappe.get_all(dt, filters=filters, pluck="name", order_by="posting_date asc, creation asc", limit=300)
		if not get_company_conf(company).offline:
			tf = dict(filters, fbr_status="Valid", fbr_invoice_number=["like", "TEST%"])
			names += frappe.get_all(dt, filters=tf, pluck="name", limit=300)
		for n in names:
			try:
				r = send_invoice(dt, n)
				frappe.db.commit()
				counts[r.get("status", "Failed")] = counts.get(r.get("status", "Failed"), 0) + 1
			except Exception:
				frappe.db.rollback()
				counts["Failed"] += 1
	return counts


@frappe.whitelist()
def get_status_summary(company):
	out = {"Valid": 0, "Invalid": 0, "Failed": 0, "Pending": 0}
	for dt in DOCTYPES:
		if not frappe.db.has_column(dt, "fbr_status"):
			continue
		extra = " and ifnull(is_consolidated,0)=0" if dt == "Sales Invoice" else ""
		for row in frappe.db.sql(
			f"select ifnull(fbr_status,'') s, count(*) c from `tab{dt}` where company=%s and docstatus=1{extra} group by s",
			company,
			as_dict=1,
		):
			key = row.s if row.s in out else "Pending"
			out[key] += row.c
	return out


@frappe.whitelist()
def get_qr(text):
	from green_einvoicing_fbr.fbr.print_utils import fbr_qr

	return fbr_qr(text, scale=6)


def retry_failed():
	"""Every 10 min: resend Automatic-mode invoices that are Pending/Failed (e.g. internet was down at the till).
	Invalid ones are not retried - they need a data fix first."""
	from frappe.utils import add_days, nowdate

	for c in frappe.get_all("Company", filters={"country": "Pakistan", "fbr_enabled": 1, "fbr_submission": "Automatic"}, pluck="name"):
		if not get_company_conf(c).token:
			continue
		for dt in DOCTYPES:
			if not frappe.db.has_column(dt, "fbr_status"):
				continue
			filters = {
				"company": c,
				"docstatus": 1,
				"fbr_status": ["in", ["Pending", "Failed"]],
				"posting_date": [">=", add_days(nowdate(), -3)],
			}
			if dt == "Sales Invoice":
				filters["is_consolidated"] = 0
			for n in frappe.get_all(dt, filters=filters, pluck="name", order_by="creation asc", limit=100):
				try:
					send_invoice(dt, n)
					frappe.db.commit()
				except Exception:
					frappe.db.rollback()


@frappe.whitelist()
def send_bulk(doctype, names):
	"""List view > select invoices > Actions > Send to FBR."""
	if doctype not in DOCTYPES:
		frappe.throw(_("Not supported"))
	if isinstance(names, str):
		names = json.loads(names)
	counts = {"Valid": 0, "Invalid": 0, "Failed": 0, "Skipped": 0}
	for n in (names or [])[:500]:
		if not frappe.has_permission(doctype, "submit", n):
			counts["Skipped"] += 1
			continue
		d = frappe.db.get_value(doctype, n, ["docstatus", "company", "fbr_status", "fbr_invoice_number"], as_dict=True)
		irn = cstr(d.fbr_invoice_number) if d else ""
		if (
			not d
			or d.docstatus != 1
			or not fbr_enabled(d.company)
			or (d.fbr_status == "Valid" and not (irn.startswith("TEST") and not get_company_conf(d.company).offline))
		):
			counts["Skipped"] += 1
			continue
		try:
			r = send_invoice(doctype, n)
			frappe.db.commit()
			counts[r.get("status", "Failed")] = counts.get(r.get("status", "Failed"), 0) + 1
		except Exception:
			frappe.db.rollback()
			counts["Failed"] += 1
	return counts
