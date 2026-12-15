frappe.query_reports["Green FBR Tax Summary"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
			default: frappe.defaults.get_user_default("Company"), get_query: () => ({ filters: { country: "Pakistan" } }) },
		{ fieldname: "fiscal_year", label: __("Fiscal Year"), fieldtype: "Link", options: "Fiscal Year", reqd: 1,
			default: (window.erpnext && erpnext.utils && erpnext.utils.get_fiscal_year)
				? erpnext.utils.get_fiscal_year(frappe.datetime.get_today())
				: frappe.defaults.get_user_default("fiscal_year") },
		{ fieldname: "periodicity", label: __("Periodicity"), fieldtype: "Select", reqd: 1, default: "Monthly",
			options: "Monthly\nQuarterly\nHalf-Yearly\nYearly" },
	],
};
