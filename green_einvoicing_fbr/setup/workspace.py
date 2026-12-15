"""Accounting workspace: own card "Green FBR Masters" next to Tax Masters (v15 Workspace + v16 Workspace Sidebar)."""

import json

import frappe

CARD = "Green FBR Masters"
REPORTS = {
	"Green FBR Status": "FBR Status",
	"Green FBR Sales Register": "FBR Sales Register",
	"Green FBR Purchase Register": "FBR Purchase Register",
	"Green FBR Tax Summary": "FBR Tax Summary",
}
OLD_REPORTS = ["Green FBR"]
TAX_LABELS = ("tax masters", "taxes", "tax")


def _is_tax(label):
	return (label or "").strip().lower() in TAX_LABELS


def add_workspace_links():
	reports = [r for r in REPORTS if frappe.db.exists("Report", r)]
	if not reports:
		return
	_v15(reports)
	_v16(reports)


def remove_workspace_links(reports=None):
	names = list(reports or []) or list(REPORTS)
	for ws_name in frappe.get_all("Workspace", filters={"module": "Accounts"}, pluck="name"):
		try:
			ws = frappe.get_doc("Workspace", ws_name)
			keep = [l for l in ws.links if l.link_to not in names and not (l.type == "Card Break" and l.label == CARD and not reports)]
			if len(keep) != len(ws.links):
				ws.links = keep
				_recount(ws)
				if not reports:
					_drop_card_block(ws)
				ws.flags.ignore_permissions = True
				ws.flags.ignore_links = True
				ws.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Green FBR: workspace cleanup", message=frappe.get_traceback())
	if frappe.db.exists("DocType", "Workspace Sidebar"):
		for child in _sidebar_children():
			for n in names:
				try:
					frappe.db.delete(child, {"link_to": n})
				except Exception:
					pass
			if not reports:
				try:
					frappe.db.delete(child, {"label": CARD})
				except Exception:
					pass


# ------------------------------------------------------------------ v15
def _recount(ws):
	for i, l in enumerate(ws.links, start=1):
		l.idx = i
	card = None
	for l in ws.links:
		if l.type == "Card Break":
			card = l
			card.link_count = 0
		elif card is not None:
			card.link_count = (card.link_count or 0) + 1


def _drop_card_block(ws):
	try:
		blocks = json.loads(ws.content or "[]")
		blocks = [b for b in blocks if (b.get("data") or {}).get("card_name") != CARD]
		ws.content = json.dumps(blocks)
	except Exception:
		pass


def _v15(reports):
	for ws_name in frappe.get_all("Workspace", filters={"module": "Accounts"}, pluck="name"):
		try:
			ws = frappe.get_doc("Workspace", ws_name)
			if not any(l.type == "Card Break" and _is_tax(l.label) for l in ws.links):
				continue
			# remove old placements (inside Tax Masters, old report names, old card)
			ws.links = [
				l
				for l in ws.links
				if l.link_to not in reports
				and l.link_to not in OLD_REPORTS
				and not (l.type == "Card Break" and l.label == CARD)
			]
			ws.append("links", {"type": "Card Break", "label": CARD, "link_count": len(reports)})
			for r in reports:
				ws.append(
					"links",
					{"type": "Link", "label": REPORTS[r], "link_type": "Report", "link_to": r, "is_query_report": 1, "onboard": 0},
				)
			_recount(ws)
			blocks = json.loads(ws.content or "[]")
			if not any((b.get("data") or {}).get("card_name") == CARD for b in blocks):
				pos = None
				for i, b in enumerate(blocks):
					if b.get("type") == "card" and _is_tax((b.get("data") or {}).get("card_name")):
						pos = i + 1
				col = 4
				if pos is not None:
					col = (blocks[pos - 1].get("data") or {}).get("col") or 4
				block = {"id": frappe.generate_hash(length=10), "type": "card", "data": {"card_name": CARD, "col": col}}
				blocks.insert(pos if pos is not None else len(blocks), block)
				ws.content = json.dumps(blocks)
			ws.flags.ignore_permissions = True
			ws.flags.ignore_links = True
			ws.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Green FBR: workspace card", message=frappe.get_traceback())


# ------------------------------------------------------------------ v16
def _sidebar_children():
	try:
		return [df.options for df in frappe.get_meta("Workspace Sidebar").get_table_fields()]
	except Exception:
		return []


def _v16(reports):
	if not frappe.db.exists("DocType", "Workspace Sidebar"):
		return
	meta = frappe.get_meta("Workspace Sidebar")
	tables = meta.get_table_fields()
	if not tables:
		return
	tf = tables[0]
	cmeta = frappe.get_meta(tf.options)
	if not (cmeta.has_field("label") and cmeta.has_field("link_to")):
		return
	type_f = "type" if cmeta.has_field("type") else None
	is_sec = lambda it: (type_f and "section" in (it.get(type_f) or "").lower()) or (not type_f and not it.get("link_to"))
	skip = ("name", "idx", "parent", "parentfield", "parenttype", "creation", "modified", "owner", "modified_by", "doctype")
	filters = {"module": "Accounts"} if meta.has_field("module") else {}
	for name in frappe.get_all("Workspace Sidebar", filters=filters, pluck="name"):
		try:
			sb = frappe.get_doc("Workspace Sidebar", name)
			items = [
				i for i in (sb.get(tf.fieldname) or []) if i.get("link_to") not in reports and i.get("link_to") not in OLD_REPORTS and i.get("label") != CARD
			]
			sec = next((k for k, i in enumerate(items) if _is_tax(i.get("label")) and is_sec(i)), None)
			if sec is None:
				continue
			pos, link_tpl = sec + 1, None
			while pos < len(items) and not is_sec(items[pos]):
				link_tpl = items[pos]
				pos += 1
			if link_tpl is None:
				continue
			sec_data = {k: v for k, v in items[sec].as_dict().items() if k not in skip}
			sec_data["label"] = CARD
			new_rows = [sec_data]
			for r in reports:
				d = {k: v for k, v in link_tpl.as_dict().items() if k not in skip}
				d.update(label=REPORTS[r], link_to=r)
				if cmeta.has_field("link_type"):
					d["link_type"] = "Report"
				if cmeta.has_field("is_query_report"):
					d["is_query_report"] = 1
				new_rows.append(d)
			sb.set(tf.fieldname, [])
			for it in items[:pos]:
				sb.append(tf.fieldname, {k: v for k, v in it.as_dict().items() if k not in skip})
			for d in new_rows:
				sb.append(tf.fieldname, d)
			for it in items[pos:]:
				sb.append(tf.fieldname, {k: v for k, v in it.as_dict().items() if k not in skip})
			sb.flags.ignore_permissions = True
			sb.flags.ignore_links = True
			sb.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Green FBR: sidebar", message=frappe.get_traceback())
