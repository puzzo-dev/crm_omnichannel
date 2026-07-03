# Copyright (c) 2026, I-Varse Technologies NG and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class OmnichannelChannelIdentity(Document):
	pass


def on_doctype_update():
	import frappe

	# One identity per (handle, channel_type). Enforced at the DB level so the
	# inbound pipeline can upsert safely under concurrency.
	frappe.db.add_unique(
		"Omnichannel Channel Identity", ["handle", "channel_type"], constraint_name="unique_handle_channel"
	)
