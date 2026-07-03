"""Identity resolution — map an external handle to a CRM record.

Order of resolution:
  1. A cached Omnichannel Channel Identity for (handle, channel_type).
  2. CRM's own phone resolver for phone-shaped channels.
  3. Email lookup (Contact / CRM Lead) for email channels.
Successful resolutions are cached back into Channel Identity.
"""

from __future__ import annotations

import frappe

_PHONE_CHANNELS = {"WhatsApp", "SMS", "Voice"}


def resolve(channel_type: str, handle: str, display_name: str = "") -> tuple[str | None, str | None]:
	"""Return (reference_doctype, reference_name) for a handle, or (None, None)."""
	if not handle:
		return None, None

	cached = frappe.db.get_value(
		"Omnichannel Channel Identity",
		{"handle": handle, "channel_type": channel_type},
		["reference_doctype", "reference_name"],
		as_dict=True,
	)
	if cached and cached.reference_doctype and cached.reference_name:
		return cached.reference_doctype, cached.reference_name

	ref_dt, ref_dn = None, None
	if channel_type in _PHONE_CHANNELS:
		ref_dt, ref_dn = _resolve_phone(handle)
	elif channel_type == "Email":
		ref_dt, ref_dn = _resolve_email(handle)

	_remember(channel_type, handle, display_name, ref_dt, ref_dn)
	return ref_dt, ref_dn


def _resolve_phone(number: str) -> tuple[str | None, str | None]:
	"""Delegate to CRM's resolver, which returns (name, doctype)."""
	try:
		fn = frappe.get_attr("crm.integrations.api.get_contact_lead_or_deal_from_number")
	except Exception:
		return None, None
	try:
		name, doctype = fn(number)
		if name and doctype:
			return doctype, name
	except Exception:
		frappe.log_error(title="Omnichannel: phone identity resolution failed")
	return None, None


def _resolve_email(email: str) -> tuple[str | None, str | None]:
	contact = frappe.db.get_value("Contact", {"email_id": email}, "name")
	if contact:
		return "Contact", contact
	if frappe.db.exists("DocType", "CRM Lead"):
		lead = frappe.db.get_value("CRM Lead", {"email": email}, "name")
		if lead:
			return "CRM Lead", lead
	return None, None


def _remember(channel_type, handle, display_name, ref_dt, ref_dn) -> None:
	"""Upsert the identity cache (idempotent under the unique DB constraint)."""
	existing = frappe.db.get_value(
		"Omnichannel Channel Identity", {"handle": handle, "channel_type": channel_type}, "name"
	)
	if existing:
		if ref_dt and ref_dn:
			frappe.db.set_value(
				"Omnichannel Channel Identity", existing,
				{"reference_doctype": ref_dt, "reference_name": ref_dn},
				update_modified=False,
			)
		return
	try:
		frappe.get_doc({
			"doctype": "Omnichannel Channel Identity",
			"handle": handle,
			"channel_type": channel_type,
			"display_name": display_name,
			"reference_doctype": ref_dt,
			"reference_name": ref_dn,
		}).insert(ignore_permissions=True)
	except frappe.DuplicateEntryError:
		pass
