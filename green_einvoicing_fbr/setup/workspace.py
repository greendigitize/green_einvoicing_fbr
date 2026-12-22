"""Accounting workspace card "Green FBR Masters".

Built only from standard Workspace links (Card Break + Link rows) plus one "card" block in the
workspace content, so it shows the same way on v15 (/app/accounting) and v16 (/desk/accounting).
No Workspace Sidebar code and no desktop icon.
"""

import json

import frappe

CARD = "Green FBR Masters"
OLD_CARDS = ("Green FBR Master", "Green FBR")
PAGE = "green-fbr-journal-voucher"

# (label, link_type, link_to)
LINKS = [
	("FBR Status", "Report", "Green FBR Status"),
	("FBR Sales Register", "Report", "Green FBR Sales Register"),
	("FBR Purchase Register", "Report", "Green FBR Purchase Register"),
	("FBR Tax Summary", "Report", "Green FBR Tax Summary"),
	("FBR HS Code (PCT)", "DocType", "Customs Tariff Number"),
	("FBR Sale Type", "DocType", "FBR Sale Type"),
	("FBR UOM", "DocType", "FBR UOM"),
	("Green Journal Voucher", "Page", PAGE),
]
REPORTS = {to: label for label, typ, to in LINKS if typ == "Report"}
OLD_REPORTS = ["Green FBR"]
TAX_LABELS = ("tax masters", "taxes", "tax")
NATIVE = {"Customs Tariff Number"}  # native ERPNext doctype: never removed outside our own card
OURS = {to for _l, _t, to in LINKS if to not in NATIVE} | set(OLD_REPORTS)


def _is_tax(label):
	return (label or "").strip().lower() in TAX_LABELS


def _is_our_card(label):
	return (label or "") == CARD or (label or "") in OLD_CARDS


def _targets():
	"""The Accounting workspace (v15 + v16). Fallback: any Accounts workspace that has a Tax card."""
	names = []
	if frappe.db.exists("Workspace", "Accounting"):
		names.append("Accounting")
	if not names:
		for n in frappe.get_all("Workspace", filters={"module": "Accounts"}, pluck="name"):
			ws = frappe.get_doc("Workspace", n)
			if any(l.type == "Card Break" and _is_tax(l.label) for l in ws.links):
				names.append(n)
				break
	return names


def _exists(link_type, link_to):
	return bool(frappe.db.exists(link_type, link_to))


def add_workspace_links():
	_drop_sidebar(OURS | {CARD, *OLD_CARDS})  # undo older v16 sidebar placement
	links = [(l, t, to) for l, t, to in LINKS if _exists(t, to)]
	if not links:
		return
	for ws_name in _targets():
		try:
			ws = frappe.get_doc("Workspace", ws_name)
			_strip(ws)
			ws.append("links", {"type": "Card Break", "label": CARD, "link_count": len(links)})
			for label, typ, to in links:
				ws.append(
					"links",
					{
						"type": "Link",
						"label": label,
						"link_type": typ,
						"link_to": to,
						"is_query_report": 1 if typ == "Report" else 0,
						"onboard": 0,
					},
				)
			_recount(ws)
			_add_card_block(ws)
			ws.flags.ignore_permissions = True
			ws.flags.ignore_links = True
			ws.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Green FBR: workspace card", message=frappe.get_traceback())
	# old placements in other Accounts workspaces (v2.0 put the card next to Tax Masters everywhere)
	for ws_name in frappe.get_all("Workspace", filters={"module": "Accounts"}, pluck="name"):
		if ws_name in _targets():
			continue
		_remove_from(ws_name)


def remove_workspace_links(reports=None):
	"""reports given -> remove only those links; empty -> remove the whole card (uninstall)."""
	names = set(reports or [])
	for ws_name in frappe.get_all("Workspace", filters={"module": "Accounts"}, pluck="name"):
		_remove_from(ws_name, names or None)
	_drop_sidebar(names or (OURS | {CARD, *OLD_CARDS}))


# ------------------------------------------------------------------ helpers
def _remove_from(ws_name, only=None):
	try:
		ws = frappe.get_doc("Workspace", ws_name)
		before = (len(ws.links), ws.content)
		if only:
			ws.links = [l for l in ws.links if l.link_to not in only]
		else:
			_strip(ws)
			_drop_card_block(ws)
		if (len(ws.links), ws.content) != before:
			_recount(ws)
			ws.flags.ignore_permissions = True
			ws.flags.ignore_links = True
			ws.save(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="Green FBR: workspace cleanup", message=frappe.get_traceback())


def _strip(ws):
	"""Remove our card break and every link that belongs to it (or points to our targets)."""
	keep, in_ours = [], False
	for l in ws.links:
		if l.type == "Card Break":
			in_ours = _is_our_card(l.label)
			if in_ours:
				continue
		elif in_ours or l.link_to in OURS:
			continue
		keep.append(l)
	ws.links = keep


def _recount(ws):
	card = None
	for i, l in enumerate(ws.links, start=1):
		l.idx = i
		if l.type == "Card Break":
			card = l
			card.link_count = 0
		elif card is not None:
			card.link_count = (card.link_count or 0) + 1


def _blocks(ws):
	try:
		return json.loads(ws.content or "[]")
	except Exception:
		return []


def _drop_card_block(ws):
	blocks = [b for b in _blocks(ws) if not _is_our_card((b.get("data") or {}).get("card_name"))]
	ws.content = json.dumps(blocks)


def _add_card_block(ws):
	blocks = [b for b in _blocks(ws) if (b.get("data") or {}).get("card_name") not in OLD_CARDS]
	if any((b.get("data") or {}).get("card_name") == CARD for b in blocks):
		ws.content = json.dumps(blocks)
		return
	pos, col = None, 4
	for i, b in enumerate(blocks):
		if b.get("type") == "card" and _is_tax((b.get("data") or {}).get("card_name")):
			pos, col = i + 1, (b.get("data") or {}).get("col") or 4
	if pos is None:
		for i, b in enumerate(blocks):
			if b.get("type") == "card":
				pos, col = i + 1, (b.get("data") or {}).get("col") or 4
	block = {"id": frappe.generate_hash(length=10), "type": "card", "data": {"card_name": CARD, "col": col}}
	blocks.insert(pos if pos is not None else len(blocks), block)
	ws.content = json.dumps(blocks)


def _drop_sidebar(names):
	"""v2.0 added rows to the v16 Workspace Sidebar; remove them (no sidebar code any more)."""
	if not frappe.db.exists("DocType", "Workspace Sidebar"):
		return
	try:
		children = [df.options for df in frappe.get_meta("Workspace Sidebar").get_table_fields()]
	except Exception:
		return
	for child in children:
		try:
			cols = frappe.get_meta(child)
			for n in names:
				if cols.has_field("link_to"):
					frappe.db.delete(child, {"link_to": n})
				if cols.has_field("label") and (n == CARD or n in OLD_CARDS):
					frappe.db.delete(child, {"label": n})
		except Exception:
			pass
