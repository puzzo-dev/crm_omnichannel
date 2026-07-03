"""WhatsApp adapter — delegates to frappe_whatsapp's ``WhatsApp Message``.

Because CRM's WhatsApp already rides on frappe_whatsapp, and frappe_whatsapp_openwa
overrides that doctype's routing, outbound sends here automatically use whichever
gateway (Meta or OpenWA) the site has configured — no gateway code lives in this app.

Inbound is bridged from an incoming ``WhatsApp Message`` (wired as a doc-event in P1);
``normalize_inbound`` accepts that document's dict shape.
"""

from __future__ import annotations

import frappe
from frappe import _

from crm_omnichannel.adapters import ChannelAdapter, InboundMessage, SendResult


class WhatsAppAdapter(ChannelAdapter):
	channel_type = "WhatsApp"

	@staticmethod
	def _available() -> bool:
		return frappe.db.exists("DocType", "WhatsApp Message")

	def send_text(self, to: str, body: str) -> SendResult:
		if not self._available():
			return SendResult(success=False, error=_("frappe_whatsapp is not installed."))
		try:
			doc = frappe.get_doc({
				"doctype": "WhatsApp Message",
				"to": to,
				"message": body,
				"type": "Outgoing",
				"message_type": "Manual",
				"content_type": "text",
			}).insert(ignore_permissions=True)
			return SendResult(success=True, external_message_id=doc.name)
		except Exception as exc:
			return SendResult(success=False, error=str(exc))

	def send_media(self, to: str, media_url: str, caption: str | None, media_type: str) -> SendResult:
		if not self._available():
			return SendResult(success=False, error=_("frappe_whatsapp is not installed."))
		try:
			doc = frappe.get_doc({
				"doctype": "WhatsApp Message",
				"to": to,
				"message": caption or "",
				"type": "Outgoing",
				"message_type": "Manual",
				"content_type": media_type or "document",
				"attach": media_url,
			}).insert(ignore_permissions=True)
			return SendResult(success=True, external_message_id=doc.name)
		except Exception as exc:
			return SendResult(success=False, error=str(exc))

	def normalize_inbound(self, payload: dict) -> InboundMessage | None:
		sender = payload.get("from") or payload.get("sender") or ""
		if not sender:
			return None
		return InboundMessage(
			external_message_id=payload.get("message_id") or payload.get("name") or "",
			external_thread_id=sender,
			sender_handle=sender,
			sender_name=payload.get("profile_name") or "",
			content_type=payload.get("content_type") or "text",
			body=payload.get("message") or "",
			timestamp=payload.get("creation"),
			raw=payload,
		)

	def capabilities(self) -> set:
		return {"text", "media", "template"}
