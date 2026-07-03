"""Channel adapters — one contract per channel.

Every channel (WhatsApp, Email, SMS, …) implements :class:`ChannelAdapter`.
Inbound and outbound both flow through it, so the inbox and routing engine never
learn which channel they are serving. Adapters are registered in the
``omnichannel_adapters`` hook and resolved via :func:`get_adapter`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import frappe
from frappe import _


@dataclass
class InboundMedia:
	filename: str
	content_type: str
	url: str | None = None        # remote URL to fetch, if the channel hosts it
	content: bytes | None = None  # inline bytes, if the channel delivered them


@dataclass
class InboundMessage:
	"""Channel-agnostic shape produced by ``normalize_inbound``."""

	external_message_id: str
	external_thread_id: str
	direction: str = "Incoming"           # Incoming | Outgoing
	sender_handle: str = ""               # phone / email / social id, normalized
	sender_name: str = ""
	content_type: str = "text"
	body: str = ""
	media: list[InboundMedia] = field(default_factory=list)
	timestamp: str | None = None
	raw: dict = field(default_factory=dict)


@dataclass
class SendResult:
	success: bool
	external_message_id: str | None = None
	error: str | None = None
	raw: dict = field(default_factory=dict)


class ChannelAdapter:
	"""Base class. ``channel`` is the configured ``Omnichannel Channel`` document."""

	channel_type: str = "base"

	def __init__(self, channel):
		self.channel = channel

	# ── outbound ─────────────────────────────────────────────────────────
	def send_text(self, to: str, body: str) -> SendResult:
		raise NotImplementedError

	def send_media(self, to: str, media_url: str, caption: str | None, media_type: str) -> SendResult:
		raise NotImplementedError

	def send_template(self, to: str, template: str, params: dict) -> SendResult:
		return SendResult(success=False, error=_("Templates are not supported on this channel."))

	# ── inbound ──────────────────────────────────────────────────────────
	def normalize_inbound(self, payload: dict) -> InboundMessage | None:
		raise NotImplementedError

	def verify_webhook(self, request) -> bool:
		"""Return True if the inbound request is authentic. Default: allow (override)."""
		return True

	# ── capability introspection (tier-aware channels override) ──────────
	def capabilities(self) -> set:
		return {"text"}


def get_adapter(channel) -> ChannelAdapter:
	"""Instantiate the adapter for a configured Omnichannel Channel."""
	if isinstance(channel, str):
		channel = frappe.get_cached_doc("Omnichannel Channel", channel)
	adapter_path = frappe.db.get_value("Omnichannel Channel Type", channel.channel_type, "adapter_path")
	if not adapter_path:
		frappe.throw(_("No adapter registered for channel type {0}.").format(channel.channel_type))
	adapter_cls = frappe.get_attr(adapter_path)
	return adapter_cls(channel)
