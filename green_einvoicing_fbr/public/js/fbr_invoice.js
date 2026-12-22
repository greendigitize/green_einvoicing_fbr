(() => {
	if (window.__green_fbr_invoice_js) return;
	window.__green_fbr_invoice_js = true;

	const M = "green_einvoicing_fbr.fbr.submit.";
	const cache = {};
	const FIELDS = ["fbr_tab", "fbr_status", "fbr_invoice_number", "fbr_datetime", "fbr_error", "fbr_qr_html", "fbr_scenario_id", "fbr_response_section", "fbr_json_html"];
	const COLORS = { Valid: "green", Invalid: "red", Failed: "orange", Pending: "blue" };

	const info = (company) => {
		if (!company) return Promise.resolve({});
		if (cache[company]) return Promise.resolve(cache[company]);
		return frappe.xcall(M + "get_company_info", { company }).then((r) => (cache[company] = r || {}));
	};

	const show_result = (r, title) => {
		const m = r || {};
		frappe.msgprint({
			title: title || __("FBR"),
			indicator: COLORS[m.status] || "gray",
			message:
				`<b>${m.status || ""}</b>` +
				(m.invoice_number ? `<br>${__("FBR Invoice No")}: <b>${m.invoice_number}</b>` : "") +
				(m.error ? `<pre style="white-space:pre-wrap;margin-top:8px">${frappe.utils.escape_html(m.error)}</pre>` : ""),
		});
	};

	const json_dialog = (title, obj) => {
		const d = new frappe.ui.Dialog({ title, size: "large", fields: [{ fieldtype: "HTML", fieldname: "j" }] });
		d.fields_dict.j.$wrapper.html(
			`<pre style="max-height:60vh;overflow:auto;font-size:11px">${frappe.utils.escape_html(JSON.stringify(obj, null, 2))}</pre>`
		);
		d.show();
	};

	const esc = (o) => frappe.utils.escape_html(typeof o === "string" ? o : JSON.stringify(o, null, 2));

	const render_qr = (frm) => {
		const f = frm.get_field("fbr_qr_html");
		if (!f) return;
		const irn = frm.doc.fbr_invoice_number;
		if (!irn) {
			f.$wrapper.html(`<div class="text-muted small" style="padding:8px 0">${__("QR appears here when FBR marks the invoice Valid.")}</div>`);
			return;
		}
		frappe.xcall(M + "get_qr", { text: irn }).then((src) => {
			const test = irn.startsWith("TEST")
				? `<div class="small" style="color:#dc2626">${__("OFFLINE TEST - not reported to FBR")}</div>`
				: "";
			f.$wrapper.html(`<div style="display:inline-block;text-align:center">
				<div class="control-label" style="margin-bottom:6px">${__("FBR QR")}</div>
				<img src="${src}" style="width:120px;height:120px;border:1px solid var(--border-color);border-radius:6px;padding:4px;background:#fff">
				<div class="small" style="color:#15803d;font-weight:600;margin-top:4px;word-break:break-all">${frappe.utils.escape_html(irn)}</div>${test}</div>`);
		});
	};

	const render_json = (frm) => {
		const f = frm.get_field("fbr_json_html");
		if (!f) return;
		let log = null;
		try {
			log = frm.doc.fbr_response ? JSON.parse(frm.doc.fbr_response) : null;
		} catch (e) {
			log = { response: frm.doc.fbr_response };
		}
		const draw = (req, res, note) => {
			const id = "gfbr-" + frappe.utils.get_random(6);
			f.$wrapper.html(`
				<div id="${id}">
					<div style="display:flex;gap:6px;align-items:center;margin-bottom:8px">
						<button class="btn btn-xs btn-default gfbr-req">${__("Request")}</button>
						${res !== null ? `<button class="btn btn-xs btn-default gfbr-res">${__("Response")}</button>` : ""}
						<button class="btn btn-xs btn-default gfbr-copy">${__("Copy")}</button>
						<span class="text-muted small">${note || ""}</span>
					</div>
					<pre class="gfbr-pre" style="max-height:340px;overflow:auto;font-size:11.5px;background:var(--control-bg);border-radius:6px;padding:10px;margin:0"></pre>
				</div>`);
			const $w = f.$wrapper.find("#" + id);
			let current = req;
			const show = (o, btn) => {
				current = o;
				$w.find(".gfbr-pre").html(esc(o));
				$w.find("button").removeClass("btn-primary");
				$w.find(btn).addClass("btn-primary");
			};
			$w.find(".gfbr-req").on("click", () => show(req, ".gfbr-req"));
			$w.find(".gfbr-res").on("click", () => show(res, ".gfbr-res"));
			$w.find(".gfbr-copy").on("click", () => frappe.utils.copy_to_clipboard(typeof current === "string" ? current : JSON.stringify(current, null, 2)));
			res !== null ? show(res, ".gfbr-res") : show(req, ".gfbr-req");
		};
		if (log) {
			const meta = [log.environment, log.http ? "HTTP " + log.http : ""].filter(Boolean).join(" · ");
			draw(log.request || {}, log.response !== undefined ? log.response : null, meta);
		} else if (!frm.is_new() && !frm.is_dirty()) {
			frappe.xcall(M + "get_fbr_payload", { doctype: frm.doctype, name: frm.doc.name })
				.then((p) => draw(p, null, __("Preview - not sent to FBR yet")))
				.catch(() => f.$wrapper.html(""));
		} else {
			f.$wrapper.html(`<div class="text-muted small">${__("Save the invoice to preview the FBR JSON.")}</div>`);
		}
	};

	// auto-send runs after commit / in background: poll until the status changes, then reload
	const poll = (frm) => {
		if (frm.__gfbr_poll) return;
		const name = frm.doc.name;
		let tries = 0;
		frm.__gfbr_poll = setInterval(() => {
			tries++;
			if (frm.doc.name !== name || tries > 20) return stop(frm);
			frappe.db.get_value(frm.doctype, name, "fbr_status").then((r) => {
				const s = (r.message || {}).fbr_status;
				if (s && s !== "Pending") {
					stop(frm);
					frm.reload_doc();
				}
			});
		}, 3000);
	};
	const stop = (frm) => {
		clearInterval(frm.__gfbr_poll);
		frm.__gfbr_poll = null;
	};

	const setup = (frm, i) => {
		const on = !!(i && i.enabled);
		FIELDS.forEach((f) => frm.get_field(f) && frm.set_df_property(f, "hidden", on ? 0 : 1));
		if (!on) return;
		frm.toggle_display("fbr_scenario_id", !!i.sandbox);
		render_qr(frm);
		render_json(frm);
		if (frm.is_new() || cint(frm.doc.is_consolidated)) return;

		const grp = __("Green FBR Compliance");
		const st = frm.doc.fbr_status || "Pending";
		if (frm.doc.docstatus === 1 && st === "Pending" && i.auto && i.has_token) poll(frm);

		if (frm.doc.docstatus === 1) {
			frm.dashboard.set_headline_alert(
				`<span class="gfbr-hl">${`FBR: <b>${__(st)}</b>${frm.doc.fbr_invoice_number ? " &mdash; " + frm.doc.fbr_invoice_number : ""}` +
					(i.offline
						? ` <span class="text-muted">(${__("Offline Test")})</span>`
						: i.sandbox
						? ` <span class="text-muted">(${__("Sandbox")})</span>`
						: "")}</span>`,
				COLORS[st] || "gray"
			);
			if (st !== "Valid" && !i.has_token) {
				frm.dashboard.set_headline_alert(
					`<span class="gfbr-hl">${`FBR: <b>${__(st)}</b> &mdash; ${__("token not set in Company > Green FBR Compliance. For testing without IRIS choose Environment = Offline Test.")}`}</span>`,
					"orange"
				);
			}
			const test_no = (frm.doc.fbr_invoice_number || "").startsWith("TEST");
			if (st !== "Valid" || (test_no && !i.offline)) {
				frm.add_custom_button(__("Send to FBR"), () => {
					frappe.call({
						method: M + "send_to_fbr",
						args: { doctype: frm.doctype, name: frm.doc.name },
						freeze: true,
						freeze_message: __("Sending to FBR..."),
						callback: (r) => {
							show_result(r.message, __("Send to FBR"));
							frm.reload_doc();
						},
					});
				}, grp);
			}
		}

		if (frm.doc.docstatus < 2 && st !== "Valid" && i.has_token) {
			frm.add_custom_button(__("Validate with FBR"), () => {
				if (frm.is_dirty()) return frappe.msgprint(__("Save the invoice first."));
				frappe.call({
					method: M + "validate_with_fbr",
					args: { doctype: frm.doctype, name: frm.doc.name },
					freeze: true,
					freeze_message: __("Validating with FBR..."),
					callback: (r) => show_result(r.message, __("FBR Validation")),
				});
			}, grp);
		}

		frm.add_custom_button(__("View FBR JSON"), () => {
			if (frm.is_dirty()) return frappe.msgprint(__("Save the invoice first."));
			frappe.xcall(M + "get_fbr_payload", { doctype: frm.doctype, name: frm.doc.name }).then((p) =>
				json_dialog(__("FBR JSON"), p)
			);
		}, grp);
	};

	const handlers = {
		refresh(frm) {
			info(frm.doc.company).then((i) => setup(frm, i));
		},
		company(frm) {
			info(frm.doc.company).then((i) => setup(frm, i));
		},
		on_submit(frm) {
			info(frm.doc.company).then((i) => {
				if (i.enabled && i.auto && i.has_token) setTimeout(() => frm.reload_doc(), 400);
			});
		},
	};

	["Sales Invoice", "POS Invoice"].forEach((dt) => frappe.ui.form.on(dt, handlers));
})();
