"""Generic inbound webhook receiver for webhook-based channels.

URL: /api/method/crm_omnichannel.api.webhook.receive?channel=<name>&token=<inbound_token>

Verifies the channel token (and the adapter's own signature check), then hands
the raw payload to the inbound pipeline in the background so the endpoint acks
fast — the reliability pattern from frappe_whatsapp_openwa.
"""

from __future__ import annotations

import frappe
from frappe import _

from crm_omnichannel.adapters import get_adapter


@frappe.whitelist(allow_guest=True)
def receive(channel: str, token: str | None = None):
	channel_doc = frappe.db.get_value(
		"Omnichannel Channel", channel, ["name", "enabled", "inbound_token"], as_dict=True
	)
	if not channel_doc or not channel_doc.enabled:
		frappe.throw(_("Unknown or disabled channel."), frappe.PermissionError)

	if channel_doc.inbound_token and token != channel_doc.inbound_token:
		frappe.throw(_("Invalid channel token."), frappe.PermissionError)

	channel_obj = frappe.get_cached_doc("Omnichannel Channel", channel_doc.name)
	if not get_adapter(channel_obj).verify_webhook(frappe.request):
		frappe.throw(_("Webhook verification failed."), frappe.AuthenticationError)

	payload = frappe.parse_json(frappe.request.get_data()) if frappe.request.data else {}

	frappe.enqueue(
		"crm_omnichannel.engine.inbound.process",
		queue="short",
		channel_name=channel_doc.name,
		payload=payload,
		enqueue_after_commit=True,
	)
	return {"status": "ok"}
