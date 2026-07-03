# Copyright (c) 2026, I-Varse Technologies NG and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class OmnichannelConversation(Document):
	pass


def on_doctype_update():
	import frappe

	# Inbox list is filtered by status/agent and sorted by recency; threads are
	# looked up by (channel, external_thread_id) during the inbound upsert.
	frappe.db.add_index("Omnichannel Conversation", ["status", "assigned_agent", "last_message_at"])
	frappe.db.add_index("Omnichannel Conversation", ["channel", "external_thread_id"])
	frappe.db.add_index("Omnichannel Conversation", ["reference_doctype", "reference_name"])
