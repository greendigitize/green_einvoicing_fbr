const GREEN_FBR_SELLER = ["fbr_ntn_cnic", "fbr_strn", "fbr_address_line1", "fbr_city", "fbr_province"];
const green_fbr_seller_req = (frm) => {
	const on = frm.doc.country === "Pakistan" && !!frm.doc.fbr_enabled && frappe.user.has_role("System Manager");
	GREEN_FBR_SELLER.forEach((f) => frm.get_field(f) && frm.toggle_reqd(f, on));
};

frappe.ui.form.on("Company", {
	country: green_fbr_seller_req,
	fbr_enabled: green_fbr_seller_req,
	refresh(frm) {
		green_fbr_seller_req(frm);
		if (frm.doc.country === "Pakistan" && frm.doc.fbr_enabled && frm.doc.fbr_environment === "Offline Test") {
			frm.dashboard.set_headline_alert(
				`<span class="gfbr-hl">${__("FBR is in <b>Offline Test</b> mode - invoices are simulated and <b>NOT reported to FBR</b>. Switch Environment to Sandbox / Production before going live.")}</span>`,
				"red"
			);
		}
		const env = frm.doc.fbr_environment || "Sandbox";
		const tok = env === "Production" ? frm.doc.fbr_production_token : frm.doc.fbr_sandbox_token;
		if (frm.doc.country === "Pakistan" && frm.doc.fbr_enabled && env !== "Offline Test" && !tok) {
			frm.dashboard.set_headline_alert(
				`<span class="gfbr-hl">${__("FBR <b>{0}</b> token is not set - invoices stay <b>Pending</b>. Paste the token from IRIS, or choose Environment = <b>Offline Test</b> to test without IRIS.", [env])}</span>`,
				"orange"
			);
		}
		if (frm.is_new() || frm.doc.country !== "Pakistan" || !frappe.user.has_role("System Manager")) return;
		const grp = __("Green FBR Compliance");
		const M = "green_einvoicing_fbr.fbr.";

		frm.add_custom_button(__("FBR Test Connection"), () => {
			frappe.call({
				method: M + "reference.test_connection",
				args: { company: frm.doc.name },
				freeze: true,
				freeze_message: __("Connecting to FBR..."),
				callback: (r) => {
					const m = r.message || {};
					frappe.msgprint({ title: __("FBR"), message: m.message, indicator: m.ok ? "green" : "red" });
				},
			});
		}, grp);

		frm.add_custom_button(__("FBR Sync Reference Data"), () => {
			frappe.call({
				method: M + "reference.sync_reference_data",
				args: { company: frm.doc.name },
				freeze: true,
				freeze_message: __("Fetching UOM / Sale Types from FBR..."),
				callback: (r) => {
					const m = r.message || {};
					frappe.msgprint({
						title: __("FBR Sync"),
						indicator: "green",
						message: __("UOM: {0}<br>Sale Types: {1}<br>HS Codes are being added in background (Customs Tariff Number).", [m.uom || 0, m.sale_types || 0]),
					});
				},
			});
		}, grp);
	},
});
