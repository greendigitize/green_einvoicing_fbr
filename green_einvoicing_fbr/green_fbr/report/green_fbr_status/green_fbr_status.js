frappe.query_reports["Green FBR Status"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
			get_query: () => ({ filters: { country: "Pakistan" } }),
		},
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "document_type", label: __("Document"), fieldtype: "Select", options: "\nSales Invoice\nPOS Invoice" },
		{ fieldname: "fbr_status", label: __("FBR Status"), fieldtype: "Select", options: "\nValid\nInvalid\nFailed\nNot Sent" },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "fbr_status" && data) {
			const c = { Valid: "#15803d", Invalid: "#dc2626", Failed: "#ea580c", Pending: "#2563eb" }[data.fbr_status] || "#64748b";
			value = `<span style="color:${c};font-weight:600">${value}</span>`;
		}
		return value;
	},
	onload(report) {
		report.page.add_inner_button(__("Send Pending to FBR"), () => {
			const f = report.get_values();
			if (!f || !f.company) return;
			frappe.confirm(__("Send all not-Valid invoices of {0} in this date range to FBR?", [f.company]), () => {
				frappe.call({
					method: "green_einvoicing_fbr.fbr.submit.send_pending",
					args: { company: f.company, from_date: f.from_date, to_date: f.to_date },
					freeze: true,
					freeze_message: __("Sending to FBR..."),
					callback: (r) => {
						const m = r.message || {};
						frappe.msgprint({
							title: __("Green FBR"),
							indicator: m.Invalid || m.Failed ? "orange" : "green",
							message: __("Valid: {0}<br>Invalid: {1}<br>Failed: {2}", [m.Valid || 0, m.Invalid || 0, m.Failed || 0]),
						});
						report.refresh();
					},
				});
			});
		});
	},
};
