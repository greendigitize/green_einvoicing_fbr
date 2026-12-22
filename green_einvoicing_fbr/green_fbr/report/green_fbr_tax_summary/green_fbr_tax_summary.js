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

frappe.query_reports["Green FBR Tax Summary"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
			default: frappe.defaults.get_user_default("Company"), get_query: () => ({ filters: { country: "Pakistan" } }) },
		{ fieldname: "fiscal_year", label: __("Fiscal Year"), fieldtype: "Link", options: "Fiscal Year",
			default: (window.erpnext && erpnext.utils && erpnext.utils.get_fiscal_year)
				? erpnext.utils.get_fiscal_year(frappe.datetime.get_today())
				: frappe.defaults.get_user_default("fiscal_year"),
			on_change(report) {
				const fy = report.get_filter_value("fiscal_year");
				if (!fy) return report.refresh();
				frappe.db.get_value("Fiscal Year", fy, ["year_start_date", "year_end_date"]).then((r) => {
					const v = r.message || {};
					report.set_filter_value({ from_date: v.year_start_date, to_date: v.year_end_date });
				});
			} },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1,
			default: frappe.defaults.get_user_default("year_start_date") || frappe.datetime.year_start() },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1,
			default: frappe.defaults.get_user_default("year_end_date") || frappe.datetime.year_end() },
		{ fieldname: "periodicity", label: __("Periodicity"), fieldtype: "Select", reqd: 1, default: "Monthly",
			options: "Monthly\nQuarterly\nHalf-Yearly\nYearly" },
	],
	onload(report) {
		green_fbr_report_live(report);
	},
};
