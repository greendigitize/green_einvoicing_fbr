// refresh every time the report page is shown (not only on filter change); first Pakistan company if no default
window.green_fbr_report_live = window.green_fbr_report_live || function (report) {
	let t = null;
	const run = () => {
		clearTimeout(t);
		t = setTimeout(() => report.refresh(), 800);
	};
	$(report.page.wrapper).off("show.green_fbr").on("show.green_fbr", run);
	if (!report.get_filter_value("company")) {
		frappe.db.get_list("Company", { filters: { country: "Pakistan" }, limit: 1, pluck: "name" }).then((r) => {
			if (r && r.length) report.set_filter_value("company", r[0]);
		});
	}
};

frappe.query_reports["Green FBR Purchase Register"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
			default: frappe.defaults.get_user_default("Company"), get_query: () => ({ filters: { country: "Pakistan" } }) },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.month_end() },
		{ fieldname: "registration", label: __("Supplier"), fieldtype: "Select", options: "\nRegistered\nUnregistered" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
	],
	onload(report) {
		green_fbr_report_live(report);
	},
};
