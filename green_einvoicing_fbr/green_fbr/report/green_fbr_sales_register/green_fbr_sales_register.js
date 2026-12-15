frappe.query_reports["Green FBR Sales Register"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
			default: frappe.defaults.get_user_default("Company"), get_query: () => ({ filters: { country: "Pakistan" } }) },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.month_end() },
		{ fieldname: "document_type", label: __("Document"), fieldtype: "Select", options: "\nSales Invoice\nPOS Invoice" },
		{ fieldname: "registration", label: __("Buyer"), fieldtype: "Select", options: "\nRegistered\nUnregistered" },
		{ fieldname: "fbr_status", label: __("FBR Status"), fieldtype: "Select", options: "\nValid\nInvalid\nFailed\nNot Sent" },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
	],
};
