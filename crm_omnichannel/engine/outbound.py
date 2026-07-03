"""Outbound pipeline — persist first, deliver in a worker with receipts.

A durable Message (status Queued) is created synchronously; a per-minute worker
dispatches it through the channel adapter and records the delivery outcome.
The full backoff/dead-letter ladder lands in P2 — P0 keeps a single retry column.
"""

from __future__ import annotations

import frappe

from crm_omnichannel.adapters import get_adapter

_BATCH = 50


def enqueue_outgoing(conversation_name: str, body: str, *, agent: str | None = None,
                     template: str | None = None, template_params: dict | None = None) -> str:
	"""Create a Queued outgoing Message and return its name. Delivery is async."""
	conv = frappe.get_cached_doc("Omnichannel Conversation", conversation_name)
	message = frappe.get_doc({
		"doctype": "Omnichannel Message",
		"conversation": conv.name,
		"direction": "Outgoing",
		"message_type": "Template" if template else "Text",
		"content_type": "text",
		"body": body,
		"template": template,
		"template_params": template_params,
		"sender_type": "Agent",
		"agent": agent or frappe.session.user,
		"delivery_status": "Queued",
		"timestamp": frappe.utils.now(),
	})
	message.insert(ignore_permissions=True)

	frappe.db.set_value("Omnichannel Conversation", conv.name, {
		"last_message_at": message.timestamp,
		"last_message_preview": (body or "").strip()[:140],
		"last_direction": "Outgoing",
	}, update_modified=True)
	return message.name


def process_outbound_queue():
	"""Scheduler entry — dispatch queued outgoing messages."""
	rows = frappe.get_all(
		"Omnichannel Message",
		filters={"direction": "Outgoing", "delivery_status": "Queued"},
		fields=["name"],
		order_by="creation asc",
		limit_page_length=_BATCH,
	)
	for row in rows:
		try:
			_dispatch(row.name)
		except Exception:
			frappe.log_error(title=f"Omnichannel outbound dispatch failed for {row.name}")


def _dispatch(message_name: str) -> None:
	message = frappe.get_doc("Omnichannel Message", message_name)
	conv = frappe.get_cached_doc("Omnichannel Conversation", message.conversation)
	channel = frappe.get_cached_doc("Omnichannel Channel", conv.channel)
	adapter = get_adapter(channel)

	recipient = conv.external_thread_id
	if message.template:
		result = adapter.send_template(recipient, message.template, message.template_params or {})
	else:
		result = adapter.send_text(recipient, message.body or "")

	if result.success:
		frappe.db.set_value("Omnichannel Message", message.name, {
			"delivery_status": "Sent",
			"external_message_id": result.external_message_id or "",
		})
	else:
		frappe.db.set_value("Omnichannel Message", message.name, {
			"delivery_status": "Failed",
			"failure_reason": (result.error or "Unknown error")[:500],
		})
	frappe.db.commit()
