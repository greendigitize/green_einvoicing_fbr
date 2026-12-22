"""Green Journal Voucher: search, view, print, PDF and Excel of ANY voucher in a simple
Account | Description | Debit | Credit layout (read from GL Entry; draft Journal Entries from the form)."""

import base64
import os
import re

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, fmt_money, formatdate, get_fullname, getdate

LIMIT = 300


# ------------------------------------------------------------------ list
@frappe.whitelist()
def get_vouchers(company=None, voucher_type=None, from_date=None, to_date=None, txt=None):
	if not frappe.has_permission("GL Entry", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	cond, val = ["is_cancelled = 0"], {}
	if company:
		cond.append("company = %(company)s")
		val["company"] = company
	if voucher_type:
		cond.append("voucher_type = %(vt)s")
		val["vt"] = voucher_type
	if from_date:
		cond.append("posting_date >= %(fd)s")
		val["fd"] = getdate(from_date)
	if to_date:
		cond.append("posting_date <= %(td)s")
		val["td"] = getdate(to_date)
	if txt:
		cond.append("(voucher_no like %(txt)s or party like %(txt)s or account like %(txt)s or remarks like %(txt)s)")
		val["txt"] = f"%{txt}%"
	rows = frappe.db.sql(
		f"""select voucher_type, voucher_no, posting_date, sum(debit) as amount,
			max(party) as party, max(remarks) as remarks, 'Submitted' as status
		from `tabGL Entry` where {' and '.join(cond)}
		group by voucher_type, voucher_no, posting_date
		order by posting_date desc, voucher_no desc limit {LIMIT}""",
		val,
		as_dict=True,
	)
	if voucher_type in (None, "", "Journal Entry") and frappe.has_permission("Journal Entry", "read"):
		f = {"docstatus": 0}
		if company:
			f["company"] = company
		if from_date and to_date:
			f["posting_date"] = ["between", [getdate(from_date), getdate(to_date)]]
		elif from_date:
			f["posting_date"] = [">=", getdate(from_date)]
		elif to_date:
			f["posting_date"] = ["<=", getdate(to_date)]
		or_f = [["name", "like", f"%{txt}%"], ["user_remark", "like", f"%{txt}%"]] if txt else None
		for d in frappe.get_list(
			"Journal Entry",
			filters=f,
			or_filters=or_f,
			fields=["name", "posting_date", "total_debit", "user_remark"],
			order_by="posting_date desc",
			limit_page_length=100,
		):
			rows.append(
				frappe._dict(
					voucher_type="Journal Entry",
					voucher_no=d.name,
					posting_date=d.posting_date,
					amount=d.total_debit,
					party=None,
					remarks=d.user_remark,
					status="Draft",
				)
			)
		rows.sort(key=lambda r: (getdate(r.posting_date) if r.posting_date else getdate("1900-01-01"), r.voucher_no), reverse=True)
	for r in rows:
		r.remarks = (r.remarks or "")[:120]
	return rows[:LIMIT]


# ------------------------------------------------------------------ one voucher
def _party_name(party_type, party):
	if not (party_type and party):
		return party or ""
	field = {"Customer": "customer_name", "Supplier": "supplier_name", "Employee": "employee_name"}.get(party_type)
	name = frappe.db.get_value(party_type, party, field) if field else None
	return name if name and name != party else party


def get_data(voucher_type, name):
	if not frappe.db.exists(voucher_type, name):
		frappe.throw(_("{0} {1} not found").format(_(voucher_type), name))
	frappe.has_permission(voucher_type, "read", name, throw=True)
	doc = frappe.get_doc(voucher_type, name)
	rows = []
	if voucher_type == "Journal Entry":
		for a in doc.accounts:
			desc = " - ".join(x for x in (_party_name(a.party_type, a.party), a.get("user_remark")) if x)
			rows.append({"account": a.account, "description": desc, "debit": flt(a.debit), "credit": flt(a.credit)})
	else:
		for g in frappe.get_all(
			"GL Entry",
			filters={"voucher_type": voucher_type, "voucher_no": name, "is_cancelled": 0},
			fields=["account", "party_type", "party", "debit", "credit", "cost_center"],
			order_by="creation asc, name asc",
		):
			rows.append(
				{
					"account": g.account,
					"description": _party_name(g.party_type, g.party),
					"debit": flt(g.debit),
					"credit": flt(g.credit),
				}
			)
	narration = doc.get("user_remark") or doc.get("remarks") or doc.get("remark") or ""
	if narration in ("No Remarks", "No remarks"):
		narration = ""
	currency = frappe.get_cached_value("Company", doc.company, "default_currency") if doc.get("company") else None
	return frappe._dict(
		doc=doc,
		voucher_type=voucher_type,
		name=name,
		company=doc.get("company"),
		posting_date=doc.get("posting_date") or doc.get("transaction_date"),
		status={0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(cint(doc.docstatus)),
		cheque_no=doc.get("cheque_no") or doc.get("reference_no"),
		narration=narration,
		rows=rows,
		total_debit=sum(r["debit"] for r in rows),
		total_credit=sum(r["credit"] for r in rows),
		currency=currency,
		issued_by=get_fullname(doc.owner),
	)


@frappe.whitelist()
def get_voucher(voucher_type, name):
	d = get_data(voucher_type, name)
	return {
		"voucher_type": d.voucher_type,
		"name": d.name,
		"status": d.status,
		"company": d.company,
		"html": build_html(d),
	}


# ------------------------------------------------------------------ html
def _letter_head(d, inline_images=False):
	doc = d.doc
	lh_name = doc.get("letter_head")
	if not lh_name and d.company:
		lh_name = frappe.get_cached_value("Company", d.company, "default_letter_head")
	if not lh_name:
		lh_name = frappe.db.get_value("Letter Head", {"is_default": 1, "disabled": 0})
	if not lh_name:
		return "", ""
	lh = frappe.get_doc("Letter Head", lh_name)
	ctx = {"doc": doc, "letter_head": lh}
	head, foot = lh.content or "", lh.get("footer") or ""
	try:
		head = frappe.render_template(head, ctx) if head else ""
		foot = frappe.render_template(foot, ctx) if foot else ""
	except Exception:
		pass
	if inline_images:
		head, foot = _inline(head), _inline(foot)
	return head, foot


_SRC = re.compile(r"""src=(["'])(/(?:private/)?files/[^"']+)\1""")


def _inline(html):
	"""PDF: embed /files images as data URIs, so wkhtmltopdf never needs the site host name."""

	def repl(m):
		url = m.group(2).split("?")[0]
		rel = url.lstrip("/")
		path = frappe.get_site_path(rel if rel.startswith("private/") else "public/" + rel)
		if not os.path.exists(path):
			return m.group(0)
		ext = os.path.splitext(path)[1].lower().lstrip(".") or "png"
		mime = {"jpg": "jpeg", "svg": "svg+xml"}.get(ext, ext)
		with open(path, "rb") as f:
			data = base64.b64encode(f.read()).decode()
		return f'src="data:image/{mime};base64,{data}"'

	return _SRC.sub(repl, html or "")


def _m(v, cur):
	return fmt_money(v, currency=None) if v else ""


CSS = """
.gjv{font-family:Arial,Helvetica,sans-serif;font-size:8.5pt;color:#1f2937}
.gjv .t{text-align:center;font-size:12pt;font-weight:700;letter-spacing:.5px;margin:6px 0 8px}
.gjv .t span{font-size:8.5pt;font-weight:600;color:#b45309;margin-left:6px}
.gjv table{width:100%;border-collapse:collapse}
.gjv .info td{padding:2px 4px;vertical-align:top}
.gjv .info .l{color:#6b7280;width:1%;white-space:nowrap}
.gjv .info .d{font-size:11pt;font-weight:700}
.gjv .g{margin-top:6px;font-size:6.5pt}
.gjv .g th{background:#f3f4f6;border:1px solid #d1d5db;padding:4px;text-align:left;font-size:7pt}
.gjv .g td{border:1px solid #e5e7eb;padding:3px 4px;vertical-align:top}
.gjv .g .n{text-align:right;white-space:nowrap;width:14%}
.gjv .g tfoot td{font-weight:700;background:#f9fafb;border-top:1px solid #9ca3af}
.gjv .nar{margin-top:6px;font-size:8pt}
.gjv .sig{margin-top:38px}
.gjv .sig td{width:33.3%;text-align:center;padding:0 14px;vertical-align:bottom}
.gjv .sig .nm{font-size:8pt;font-weight:600;min-height:12px}
.gjv .sig .ln{border-top:1px solid #374151;padding-top:3px;color:#4b5563}
"""


def build_html(d, inline_images=False):
	head, foot = _letter_head(d, inline_images)
	e = escape_html
	title = _("Journal Voucher") if d.voucher_type == "Journal Entry" else _(d.voucher_type)
	status = "" if d.status == "Submitted" else f"<span>{e(_(d.status))}</span>"
	body = "".join(
		f"<tr><td>{e(r['account'])}</td><td>{e(r['description'] or '')}</td>"
		f"<td class='n'>{_m(r['debit'], d.currency)}</td><td class='n'>{_m(r['credit'], d.currency)}</td></tr>"
		for r in d.rows
	) or f"<tr><td colspan='4' style='text-align:center;color:#9ca3af'>{e(_('No ledger entries'))}</td></tr>"
	cheque = (
		f"<td class='l'>{e(_('Reference'))}</td><td>{e(d.cheque_no)}</td>" if d.cheque_no else "<td></td><td></td>"
	)
	nar = f"<div class='nar'><b>{e(_('Narration'))}:</b> {e(d.narration)}</div>" if d.narration else ""
	return f"""<style>{CSS}</style><div class="gjv">
{head}
<div class="t">{e(title)}{status}</div>
<table class="info"><tr>
<td class="l">{e(_('Voucher No'))}</td><td><b>{e(d.name)}</b></td>
<td class="l">{e(_('Date'))}</td><td class="d">{formatdate(d.posting_date) if d.posting_date else ''}</td>
</tr><tr><td class="l">{e(_('Company'))}</td><td>{e(d.company or '')}</td>{cheque}</tr></table>
<table class="g"><thead><tr><th>{e(_('Account'))}</th><th>{e(_('Description'))}</th>
<th class="n" style="text-align:right">{e(_('Debit'))}</th><th class="n" style="text-align:right">{e(_('Credit'))}</th></tr></thead>
<tbody>{body}</tbody>
<tfoot><tr><td colspan="2" style="text-align:right">{e(_('Total'))}{(' (' + e(d.currency) + ')') if d.currency else ''}</td>
<td class="n">{fmt_money(d.total_debit)}</td><td class="n">{fmt_money(d.total_credit)}</td></tr></tfoot></table>
{nar}
<table class="sig"><tr>
<td><div class="nm">{e(d.issued_by or '')}</div><div class="ln">{e(_('Issued by'))}</div></td>
<td><div class="nm"></div><div class="ln">{e(_('Checked by'))}</div></td>
<td><div class="nm"></div><div class="ln">{e(_('Approved by'))}</div></td>
</tr></table>
{foot}
</div>"""


def _page(html):
	return (
		'<!DOCTYPE html><html><head><meta charset="utf-8">'
		'<meta name="pdfkit-page-size" content="A4">'
		'<meta name="pdfkit-margin-top" content="10mm"><meta name="pdfkit-margin-bottom" content="10mm">'
		'<meta name="pdfkit-margin-left" content="10mm"><meta name="pdfkit-margin-right" content="10mm">'
		f"</head><body>{html}</body></html>"
	)


@frappe.whitelist()
def get_print_html(voucher_type, name):
	return _page(build_html(get_data(voucher_type, name)))


@frappe.whitelist()
def download_pdf(voucher_type, name):
	from frappe.utils.pdf import get_pdf

	d = get_data(voucher_type, name)
	frappe.local.response.filename = f"{name}.pdf"
	frappe.local.response.filecontent = get_pdf(_page(build_html(d, inline_images=True)))
	frappe.local.response.type = "pdf"


@frappe.whitelist()
def download_excel(voucher_type, name):
	from frappe.utils.xlsxutils import make_xlsx

	d = get_data(voucher_type, name)
	data = [
		[_("Voucher Type"), _(d.voucher_type)],
		[_("Voucher No"), d.name],
		[_("Date"), formatdate(d.posting_date) if d.posting_date else ""],
		[_("Company"), d.company or ""],
		[],
		[_("Account"), _("Description"), _("Debit"), _("Credit")],
	]
	data += [[r["account"], r["description"], r["debit"], r["credit"]] for r in d.rows]
	data += [["", _("Total"), d.total_debit, d.total_credit], []]
	if d.narration:
		data.append([_("Narration"), d.narration])
	data.append([_("Issued by"), d.issued_by or ""])
	xlsx = make_xlsx(data, "Voucher")
	frappe.local.response.filename = f"{name}.xlsx"
	frappe.local.response.filecontent = xlsx.getvalue()
	frappe.local.response.type = "binary"
