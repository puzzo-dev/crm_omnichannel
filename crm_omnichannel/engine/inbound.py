"""Inbound pipeline — turn a normalized channel event into a threaded Message.

Runs in a background job (enqueued by the webhook receiver), so the commits it
needs are legal on Frappe v16, which forbids commits inside document hooks.
"""

from __future__ import annotations

import frappe

from crm_omnichannel.adapters import InboundMessage, get_adapter
from crm_omnichannel.engine import identity, media

_DEDUP_TTL = 86_400  # 24h


def claim(channel_type: str, external_message_id: str) -> bool:
	"""Atomically claim an inbound event. True → process; False → duplicate."""
	if not external_message_id:
		return True
	key = f"omnichannel:inbound:{channel_type}:{external_message_id}"
	return frappe.cache().set(key, "1", nx=True, ex=_DEDUP_TTL) is not None


def process(channel_name: str, payload: dict) -> str | None:
	"""Normalize + thread + persist one inbound event. Returns the Message name."""
	channel = frappe.get_cached_doc("Omnichannel Channel", channel_name)
	adapter = get_adapter(channel)
	msg = adapter.normalize_inbound(payload)
	if msg is None:
		return None
	if not claim(channel.channel_type, msg.external_message_id):
		return None

	ref_dt, ref_dn = identity.resolve(channel.channel_type, msg.sender_handle, msg.sender_name)
	conversation = _upsert_conversation(channel, msg, ref_dt, ref_dn)
	message = _append_message(conversation, channel, msg)
	_touch_conversation(conversation, msg)
	frappe.db.commit()

	frappe.publish_realtime(
		"omnichannel:new_message",
		{"conversation": conversation.name, "message": message.name},
		after_commit=True,
	)
	return message.name


def _upsert_conversation(channel, msg: InboundMessage, ref_dt, ref_dn):
	name = frappe.db.get_value(
		"Omnichannel Conversation",
		{
			"channel": channel.name,
			"external_thread_id": msg.external_thread_id,
			"status": ["in", ["Open", "Pending", "Snoozed"]],
		},
		"name",
		order_by="last_message_at desc",
	)
	if name:
		return frappe.get_doc("Omnichannel Conversation", name)

	return frappe.get_doc({
		"doctype": "Omnichannel Conversation",
		"channel": channel.name,
		"external_thread_id": msg.external_thread_id,
		"title": msg.sender_name or msg.sender_handle or _("New conversation"),
		"status": "Open",
		"reference_doctype": ref_dt,
		"reference_name": ref_dn,
		"last_direction": "Incoming",
	}).insert(ignore_permissions=True)


def _append_message(conversation, channel, msg: InboundMessage):
	message = frappe.get_doc({
		"doctype": "Omnichannel Message",
		"conversation": conversation.name,
		"direction": "Incoming",
		"message_type": "Media" if msg.media else "Text",
		"content_type": msg.content_type,
		"body": msg.body,
		"external_message_id": msg.external_message_id,
		"sender_type": "Contact",
		"sender_handle": msg.sender_handle,
		"delivery_status": "Delivered",
		"timestamp": msg.timestamp or frappe.utils.now(),
	})
	message.insert(ignore_permissions=True)

	if msg.media:
		is_private = channel.media_visibility != "Public (CDN)"
		headers = None
		token = channel.get_password("access_token", raise_exception=False)
		if token:
			headers = {"Authorization": f"Bearer {token}"}
		for item in msg.media:
			row = media.store_for_message(
				item, message_name=message.name, is_private=is_private, fetch_headers=headers
			)
			if row:
				message.append("attachments", row)
		message.save(ignore_permissions=True)
	return message


def _touch_conversation(conversation, msg: InboundMessage) -> None:
	preview = (msg.body or "").strip()[:140] or ("[media]" if msg.media else "")
	frappe.db.set_value("Omnichannel Conversation", conversation.name, {
		"last_message_at": msg.timestamp or frappe.utils.now(),
		"last_message_preview": preview,
		"last_direction": "Incoming",
		"unread_count": (conversation.unread_count or 0) + 1,
		"status": "Open" if conversation.status in ("Resolved", "Closed", "Snoozed") else conversation.status,
	}, update_modified=True)


def _(txt):  # local shim so this module needs no import when frappe._ is unavailable in tests
	try:
		return frappe._(txt)
	except Exception:
		return txt
