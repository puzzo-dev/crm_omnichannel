"""Email adapter — outbound via ``frappe.sendmail``; inbound bridged from an
incoming ``Communication`` (wired as a doc-event in P1)."""

from __future__ import annotations

import frappe

from crm_omnichannel.adapters import ChannelAdapter, InboundMessage, SendResult


class EmailAdapter(ChannelAdapter):
	channel_type = "Email"

	def send_text(self, to: str, body: str) -> SendResult:
		try:
			subject = self._subject()
			frappe.sendmail(recipients=[to], subject=subject, message=body, now=False)
			return SendResult(success=True)
		except Exception as exc:
			return SendResult(success=False, error=str(exc))

	def send_media(self, to: str, media_url: str, caption: str | None, media_type: str) -> SendResult:
		# For P0, media is delivered as a link within the body.
		body = f"{caption or ''}<br><a href='{media_url}'>{media_url}</a>"
		return self.send_text(to, body)

	def _subject(self) -> str:
		return self.channel.get("channel_name") or "Message"

	def normalize_inbound(self, payload: dict) -> InboundMessage | None:
		sender = payload.get("sender") or payload.get("from") or ""
		if not sender:
			return None
		return InboundMessage(
			external_message_id=payload.get("message_id") or payload.get("name") or "",
			external_thread_id=(payload.get("reference") or sender),
			sender_handle=sender,
			sender_name=payload.get("sender_full_name") or "",
			content_type="text",
			body=payload.get("content") or "",
			timestamp=payload.get("communication_date") or payload.get("creation"),
			raw=payload,
		)

	def capabilities(self) -> set:
		return {"text", "media"}
