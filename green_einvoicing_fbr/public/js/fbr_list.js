// FBR Status column colours + bulk "Send to FBR" in the list Actions menu
(() => {
	const COLORS = { Valid: "green", Invalid: "red", Failed: "orange", Pending: "blue" };
	["Sales Invoice", "POS Invoice"].forEach((dt) => {
		const s = (frappe.listview_settings[dt] = frappe.listview_settings[dt] || {});
		s.formatters = Object.assign(s.formatters || {}, {
			fbr_status(value) {
				if (!value) return "";
				const c = COLORS[value] || "gray";
				return `<span class="indicator-pill ${c} filterable ellipsis" data-filter="fbr_status,=,${value}">
					<span class="ellipsis">${__(value)}</span></span>`;
			},
		});
		if (s.__green_fbr) return;
		s.__green_fbr = true;
		const prev = s.onload;
		s.onload = function (listview) {
			if (prev) prev.apply(this, arguments);
			listview.page.add_actions_menu_item(__("Send to FBR"), () => {
				const names = listview.get_checked_items(true);
				if (!names.length) return frappe.msgprint(__("Select invoices first."));
				frappe.confirm(__("Send {0} selected invoice(s) to FBR?", [names.length]), () => {
					frappe.call({
						method: "green_einvoicing_fbr.fbr.submit.send_bulk",
						args: { doctype: dt, names },
						freeze: true,
						freeze_message: __("Sending to FBR..."),
						callback: (r) => {
							const m = r.message || {};
							frappe.msgprint({
								title: __("Green FBR"),
								indicator: m.Invalid || m.Failed ? "orange" : "green",
								message: __("Valid: {0}<br>Invalid: {1}<br>Failed: {2}<br>Skipped (draft / already Valid / not FBR): {3}", [
									m.Valid || 0, m.Invalid || 0, m.Failed || 0, m.Skipped || 0,
								]),
							});
							listview.refresh();
						},
					});
				});
			}, false);
		};
	});
})();
