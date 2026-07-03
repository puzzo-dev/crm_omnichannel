# Copyright (c) 2026, I-Varse Technologies NG and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class OmnichannelMessage(Document):
	pass


def on_doctype_update():
	import frappe

	# Threads render messages in chronological order.
	frappe.db.add_index("Omnichannel Message", ["conversation", "timestamp"])
