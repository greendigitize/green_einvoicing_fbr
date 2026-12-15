import frappe
from frappe.model.document import Document


class FBRSaleType(Document):
	def on_update(self):
		if self.is_default:
			frappe.db.sql(
				"update `tabFBR Sale Type` set is_default=0 where name!=%s and is_default=1", self.name
			)
