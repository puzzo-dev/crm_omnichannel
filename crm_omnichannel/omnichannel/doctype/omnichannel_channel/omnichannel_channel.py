# Copyright (c) 2026, I-Varse Technologies NG and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class OmnichannelChannel(Document):
	def before_insert(self):
		if not self.inbound_token:
			self.inbound_token = frappe.generate_hash(length=24)
