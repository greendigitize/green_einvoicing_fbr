"""Period-wise tax summary straight from the General Ledger (Monthly / Quarterly / Half-Yearly / Yearly)."""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, formatdate, getdate

STEPS = {"Monthly": 1, "Quarterly": 3, "Half-Yearly": 6, "Yearly": 12}

# fbr_tax_type -> (column, sign) ; sign 1 = credit - debit (liability), -1 = debit - credit
COLS = [
	("Sales Tax", "output_tax", "Output Sales Tax", 1),
	("Further Tax", "further_tax", "Further Tax", 1),
	("Extra Tax", "extra_tax", "Extra Tax", 1),
	("FED", "fed", "FED", 1),
	("Input Tax", "input_tax", "Input Sales Tax", -1),
	("ST Withheld", "st_withheld", "ST Withheld by Customers", -1),
	("ST Withholding Payable", "st_withholding", "ST Withholding Payable", 1),
	("Provincial Sales Tax", "provincial_tax", "Provincial Services Tax", 1),
	("Advance Income Tax", "advance_tax", "Advance Income Tax 236G/H", 1),
]


def get_periods(start, end, periodicity):
	step = STEPS.get(periodicity or "Monthly", 1)
	out, s = [], getdate(start)
	end = getdate(end)
	while s <= end:
		e = min(getdate(add_days(add_months(s, step), -1)), end)
		if step == 1:
			label = formatdate(s, "MMM yyyy")
		elif step == 12:
			label = f"{formatdate(s, 'MMM yyyy')} - {formatdate(e, 'MMM yyyy')}"
		else:
			label = f"{formatdate(s, 'MMM')} - {formatdate(e, 'MMM yyyy')}"
		out.append((s, e, label))
		s = getdate(add_days(e, 1))
	return out


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not f.company:
		return get_columns(), []
	fy_s = fy_e = None
	if f.fiscal_year:
		fy_s, fy_e = frappe.db.get_value("Fiscal Year", f.fiscal_year, ["year_start_date", "year_end_date"]) or (None, None)
	ys = getdate(f.from_date or fy_s or getdate().replace(month=1, day=1))
	ye = getdate(f.to_date or fy_e or getdate())
	if ys > ye:
		frappe.throw(_("From Date must be before To Date"))
	# periods stay aligned to the fiscal year (quarters / halves), then clipped to From - To
	anchor = getdate(fy_s) if fy_s and getdate(fy_s) <= ys else ys.replace(day=1)
	periods = []
	for s, e, label in get_periods(anchor, ye, f.periodicity):
		if e < ys:
			continue
		periods.append((max(s, ys), e, label))

	acc_type = {
		a.name: a.fbr_tax_type
		for a in frappe.get_all(
			"Account",
			filters={"company": f.company, "is_group": 0, "fbr_tax_type": ["is", "set"]},
			fields=["name", "fbr_tax_type"],
		)
	}
	rows = []
	if acc_type:
		rows = frappe.db.sql(
			"""select account, posting_date, sum(credit) - sum(debit) as amt
			from `tabGL Entry`
			where company=%s and is_cancelled=0 and posting_date between %s and %s and account in %s
			group by account, posting_date""",
			(f.company, ys, ye, tuple(acc_type)),
			as_dict=1,
		)

	data = []
	for s, e, label in periods:
		d = {"period": label, "from_date": s, "to_date": e}
		for _t, fn, _l, _sg in COLS:
			d[fn] = 0.0
		for r in rows:
			if s <= getdate(r.posting_date) <= e:
				for t, fn, _l, sg in COLS:
					if acc_type.get(r.account) == t:
						d[fn] += sg * flt(r.amt)
		d["net_fbr"] = d["output_tax"] + d["further_tax"] + d["extra_tax"] + d["fed"] - d["input_tax"] - d["st_withheld"]
		data.append(d)

	chart = {
		"data": {
			"labels": [d["period"] for d in data],
			"datasets": [
				{"name": _("Output (FBR)"), "values": [d["output_tax"] + d["further_tax"] + d["extra_tax"] + d["fed"] for d in data]},
				{"name": _("Input"), "values": [d["input_tax"] for d in data]},
				{"name": _("Net Payable"), "values": [d["net_fbr"] for d in data]},
			],
		},
		"type": "bar",
		"colors": ["#15803d", "#f97316", "#2563eb"],
		"fieldtype": "Currency",
	}
	tot_out = sum(d["output_tax"] + d["further_tax"] + d["extra_tax"] + d["fed"] for d in data)
	tot_in = sum(d["input_tax"] for d in data)
	summary = [
		{"value": tot_out, "label": _("Output Tax (FBR)"), "indicator": "Green", "datatype": "Currency"},
		{"value": tot_in, "label": _("Input Tax"), "indicator": "Orange", "datatype": "Currency"},
		{"value": sum(d["net_fbr"] for d in data), "label": _("Net Payable to FBR"), "indicator": "Blue", "datatype": "Currency"},
		{"value": sum(d["provincial_tax"] for d in data), "label": _("Provincial Services Tax"), "indicator": "Red", "datatype": "Currency"},
	]
	return get_columns(), data, None, chart, summary


def get_columns():
	cols = [{"fieldname": "period", "label": _("Period"), "fieldtype": "Data", "width": 170}]
	for _t, fn, label, _sg in COLS:
		cols.append({"fieldname": fn, "label": _(label), "fieldtype": "Currency", "width": 130})
	cols.append({"fieldname": "net_fbr", "label": _("Net Payable to FBR"), "fieldtype": "Currency", "width": 150})
	return cols
