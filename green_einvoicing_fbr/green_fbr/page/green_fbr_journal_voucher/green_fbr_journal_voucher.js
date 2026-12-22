const GJV_PAGE = "green-fbr-journal-voucher";
const GJV_M = "green_einvoicing_fbr.green_fbr.page.green_fbr_journal_voucher.green_fbr_journal_voucher.";

frappe.pages[GJV_PAGE].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Green Journal Voucher"), single_column: true });
	wrapper.gjv = new GreenFBRJournalVoucher(page, wrapper);
};

frappe.pages[GJV_PAGE].on_page_show = function (wrapper) {
	wrapper.gjv && wrapper.gjv.route();
};

class GreenFBRJournalVoucher {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.$body = $(`<div class="gjv-wrap" style="padding:var(--padding-md) 0"></div>`).appendTo(page.main);
		this.make_filters();
		page.set_primary_action(__("New Voucher"), () => frappe.new_doc("Journal Entry"), "add");
		this._t = null;
	}

	make_filters() {
		const p = this.page;
		const run = () => this.refresh_list();
		this.f = {
			company: p.add_field({
				fieldname: "company",
				label: __("Company"),
				fieldtype: "Link",
				options: "Company",
				default: frappe.defaults.get_user_default("Company"),
				change: run,
			}),
			voucher_type: p.add_field({
				fieldname: "voucher_type",
				label: __("Voucher Type"),
				fieldtype: "Select",
				options: ["", "Journal Entry", "Sales Invoice", "Purchase Invoice", "Payment Entry", "POS Invoice", "Stock Entry", "Purchase Receipt", "Delivery Note"].join("\n"),
				change: run,
			}),
			from_date: p.add_field({
				fieldname: "from_date",
				label: __("From Date"),
				fieldtype: "Date",
				default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
				change: run,
			}),
			to_date: p.add_field({
				fieldname: "to_date",
				label: __("To Date"),
				fieldtype: "Date",
				default: frappe.datetime.get_today(),
				change: run,
			}),
			txt: p.add_field({ fieldname: "txt", label: __("Search"), fieldtype: "Data", change: run }),
		};
		if (!this.f.company.get_value()) {
			frappe.db.get_list("Company", { limit: 1, pluck: "name" }).then((r) => {
				if (r && r.length) this.f.company.set_value(r[0]);
			});
		}
	}

	route() {
		const r = frappe.get_route();
		clearTimeout(this._t);
		this._t = setTimeout(() => {
			if (r.length >= 3) this.show_voucher(r[1], r.slice(2).join("/"));
			else this.refresh_list();
		}, 300);
	}

	set_filters_visible(on) {
		this.page.page_form && this.page.page_form.toggle(on);
		this.page.clear_inner_toolbar();
	}

	refresh_list() {
		if (frappe.get_route().length >= 3) return;
		clearTimeout(this._lt);
		this._lt = setTimeout(() => this._list(), 250);
	}

	_list() {
		this.set_filters_visible(true);
		this.page.set_title(__("Green Journal Voucher"));
		const args = {};
		Object.keys(this.f).forEach((k) => (args[k] = this.f[k].get_value()));
		this.$body.html(`<div class="text-muted" style="padding:20px">${__("Loading...")}</div>`);
		frappe.xcall(GJV_M + "get_vouchers", args).then((rows) => {
			rows = rows || [];
			if (!rows.length) {
				this.$body.html(`<div class="text-muted text-center" style="padding:40px">${__("No vouchers found")}</div>`);
				return;
			}
			const e = frappe.utils.escape_html;
			const tr = rows
				.map(
					(r) => `<tr class="gjv-row" data-vt="${e(r.voucher_type)}" data-name="${e(r.voucher_no)}" style="cursor:pointer">
					<td>${frappe.datetime.str_to_user(r.posting_date) || ""}</td>
					<td>${e(__(r.voucher_type))}</td>
					<td><b>${e(r.voucher_no)}</b>${r.status === "Draft" ? ` <span class="indicator-pill red">${__("Draft")}</span>` : ""}</td>
					<td>${e(r.party || "")}</td>
					<td class="text-muted" style="max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${e(r.remarks || "")}</td>
					<td class="text-right" style="white-space:nowrap">${format_currency(r.amount || 0)}</td></tr>`
				)
				.join("");
			this.$body.html(`<div class="frappe-card" style="padding:0;overflow:auto">
				<table class="table table-hover" style="margin:0;font-size:var(--text-sm)">
				<thead style="background:var(--subtle-fg)"><tr>
				<th>${__("Date")}</th><th>${__("Voucher Type")}</th><th>${__("Voucher No")}</th>
				<th>${__("Party")}</th><th>${__("Remarks")}</th><th class="text-right">${__("Amount")}</th></tr></thead>
				<tbody>${tr}</tbody></table></div>
				<div class="text-muted small" style="margin-top:6px">${__("Showing {0} vouchers", [rows.length])}</div>`);
			this.$body.find(".gjv-row").on("click", (ev) => {
				const $r = $(ev.currentTarget);
				frappe.set_route(GJV_PAGE, $r.attr("data-vt"), $r.attr("data-name"));
			});
		});
	}

	show_voucher(vt, name) {
		this.set_filters_visible(false);
		this.page.set_title(name);
		const q = `voucher_type=${encodeURIComponent(vt)}&name=${encodeURIComponent(name)}`;
		const p = this.page;
		p.add_inner_button(__("Back"), () => frappe.set_route(GJV_PAGE));
		p.add_inner_button(__("Print"), () =>
			frappe.xcall(GJV_M + "get_print_html", { voucher_type: vt, name }).then((html) => {
				const w = window.open("", "_blank");
				if (!w) return frappe.msgprint(__("Please allow pop-ups to print."));
				w.document.write(html);
				w.document.close();
				setTimeout(() => {
					w.focus();
					w.print();
				}, 500);
			})
		);
		p.add_inner_button(__("PDF"), () => window.open(`/api/method/${GJV_M}download_pdf?${q}`));
		p.add_inner_button(__("Excel"), () => window.open(`/api/method/${GJV_M}download_excel?${q}`));
		p.add_inner_button(__("Open {0}", [__(vt)]), () => frappe.set_route("Form", vt, name));
		this.$body.html(`<div class="text-muted" style="padding:20px">${__("Loading...")}</div>`);
		frappe.xcall(GJV_M + "get_voucher", { voucher_type: vt, name }).then((r) => {
			this.$body.html(`<div class="frappe-card" style="max-width:900px;margin:0 auto;padding:24px;background:#fff">${r.html}</div>`);
		});
	}
}
