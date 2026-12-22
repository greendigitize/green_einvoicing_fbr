const GREEN_FBR_SELLER = ["fbr_ntn_cnic", "fbr_strn", "fbr_address_line1", "fbr_city", "fbr_province"];
const green_fbr_seller_req = (frm) => {
	const on = frm.doc.country === "Pakistan" && !!frm.doc.fbr_enabled && frappe.user.has_role("System Manager");
	GREEN_FBR_SELLER.forEach((f) => frm.get_field(f) && frm.toggle_reqd(f, on));
};

// status strip at the top of the Green FBR Compliance tab (same idea as Green ZATCA)
const GREEN_FBR_STRIP = {
	green: ["var(--green-50, #ecfdf3)", "var(--green-700, #15803d)", "var(--green-100, #dcfce7)"],
	blue: ["var(--blue-50, #eff6ff)", "var(--blue-700, #1d4ed8)", "var(--blue-100, #dbeafe)"],
	orange: ["var(--orange-50, #fff7ed)", "var(--orange-700, #c2410c)", "var(--orange-100, #ffedd5)"],
	red: ["var(--red-50, #fef2f2)", "var(--red-700, #b91c1c)", "var(--red-100, #fee2e2)"],
	gray: ["var(--gray-50, #f9fafb)", "var(--gray-700, #374151)", "var(--gray-200, #e5e7eb)"],
};
const green_fbr_stage = (frm) => {
	// the strip sits inside the "FBR Digital Invoicing (PRAL)" section, just above its heading (like Green ZATCA)
	const sec = frm.fields_dict.fbr_sb_main;
	const $sec = sec && sec.wrapper ? $(sec.wrapper) : null;
	if (!$sec) return;
	$sec.find(".gfbr-stage").remove();
	if (frm.is_new() || frm.doc.country !== "Pakistan" || !frappe.user.has_role("System Manager")) return;
	frappe.xcall("green_einvoicing_fbr.fbr.reference.get_stage", { company: frm.doc.name }).then((r) => {
		$sec.find(".gfbr-stage").remove();
		if (!r || !r.text) return;
		const [bg, fg, bd] = GREEN_FBR_STRIP[r.color] || GREEN_FBR_STRIP.gray;
		const $strip = $(
			`<div class="gfbr-stage" style="background:${bg};color:${fg};border:1px solid ${bd};border-radius:8px;padding:6px 14px;margin:4px 15px 10px;font-size:calc(var(--text-md, 13px) - 1px);line-height:1.4">${r.text}</div>`
		);
		const $head = $sec.find(".section-head").first();
		$head.length ? $head.before($strip) : $sec.prepend($strip);
	});
};

frappe.ui.form.on("Company", {
	country: green_fbr_seller_req,
	fbr_enabled: green_fbr_seller_req,
	refresh(frm) {
		green_fbr_seller_req(frm);
		green_fbr_stage(frm);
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
					green_fbr_stage(frm);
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
					green_fbr_stage(frm);
				},
			});
		}, grp);
	},
});
