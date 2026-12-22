// Green FBR Item / Customer / Supplier tabs
(() => {
	if (window.__green_fbr_party_js) return;
	window.__green_fbr_party_js = true;

	const TABS = { Item: "fbr_item_tab", Supplier: "fbr_supplier_tab", Customer: "fbr_customer_tab" };
	const REQ = ["fbr_ntn_cnic", "fbr_strn", "fbr_province", "fbr_address_line1"];

	const has = () =>
		window.__green_fbr_has_company !== undefined
			? Promise.resolve(window.__green_fbr_has_company)
			: frappe
					.xcall("green_einvoicing_fbr.fbr.reference.has_fbr_company")
					.then((h) => (window.__green_fbr_has_company = !!h));

	const registered = (frm) =>
		frm.doc.fbr_registration_type
			? frm.doc.fbr_registration_type === "Registered"
			: !!(frm.doc.fbr_ntn_cnic || frm.doc.tax_id);

	const toggle_req = (frm) => {
		if (!frm.get_field("fbr_ntn_cnic")) return;
		const on = frm.doctype === "Customer" && window.__green_fbr_has_company && registered(frm);
		REQ.forEach((f) => frm.toggle_reqd(f, !!on));
	};

	const refresh = (frm) =>
		has().then((h) => {
			const tab = TABS[frm.doctype];
			if (tab && frm.get_field(tab)) frm.set_df_property(tab, "hidden", h ? 0 : 1);
			if (!h) return;
			toggle_req(frm);
			if (frm.doctype === "Customer" && !frm.is_new() && frm.doc.tax_id) {
				frm.add_custom_button(
					__("Check FBR Registration"),
					() =>
						frappe.call({
							method: "green_einvoicing_fbr.fbr.reference.check_customer_registration",
							args: { customer: frm.doc.name },
							freeze: true,
							freeze_message: __("Checking with FBR..."),
							callback: (r) => {
								frappe.show_alert({ message: __("FBR: {0}", [r.message]), indicator: "green" });
								frm.reload_doc();
							},
						}),
					__("Green FBR Compliance")
				);
			}
		});

	const party = {
		refresh,
		fbr_registration_type: toggle_req,
		fbr_ntn_cnic: toggle_req,
		tax_id: toggle_req,
	};
	frappe.ui.form.on("Item", { refresh });
	frappe.ui.form.on("Customer", party);
	frappe.ui.form.on("Supplier", party);
})();
