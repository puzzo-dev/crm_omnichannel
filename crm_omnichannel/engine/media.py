"""Store inbound channel media through the configured storage backend.

Streams the download with a hard size cap (the guard proven in
frappe_whatsapp_openwa), hands the bytes to the active backend, and returns an
attachment row dict ready to append to an Omnichannel Message.
"""

from __future__ import annotations

import frappe

from crm_omnichannel.adapters import InboundMedia
from crm_omnichannel.storage import get_storage_backend

_DEFAULT_MAX_BYTES = 50 * 1024 * 1024


def _max_bytes() -> int:
	return int(frappe.db.get_single_value("Omnichannel Settings", "media_max_bytes") or _DEFAULT_MAX_BYTES)


def _fetch(media: InboundMedia, headers: dict | None) -> bytes | None:
	if media.content is not None:
		if len(media.content) > _max_bytes():
			frappe.log_error(title="Omnichannel media: inline content exceeds cap")
			return None
		return media.content
	if not media.url:
		return None

	import httpx

	cap = _max_bytes()
	try:
		with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers or {}) as client:
			with client.stream("GET", media.url) as resp:
				resp.raise_for_status()
				declared = resp.headers.get("content-length")
				if declared and int(declared) > cap:
					frappe.log_error(title="Omnichannel media: declared size exceeds cap")
					return None
				chunks, total = [], 0
				for chunk in resp.iter_bytes(chunk_size=65_536):
					total += len(chunk)
					if total > cap:
						frappe.log_error(title="Omnichannel media: stream exceeded cap, aborted")
						return None
					chunks.append(chunk)
				return b"".join(chunks)
	except Exception as exc:
		frappe.log_error(title="Omnichannel media fetch failed", message=str(exc))
		return None


def store_for_message(media: InboundMedia, *, message_name: str, is_private: bool,
                      fetch_headers: dict | None = None) -> dict | None:
	"""Persist one media item and return an attachment row for the Message."""
	content = _fetch(media, fetch_headers)
	if content is None:
		return None

	backend = get_storage_backend()
	obj = backend.put(
		content,
		filename=media.filename or "attachment",
		content_type=media.content_type or "application/octet-stream",
		is_private=is_private,
		attach_to=("Omnichannel Message", message_name),
	)
	return {
		"file": obj.file_doc,
		"file_url": obj.url,
		"file_name": obj.file_name,
		"content_type": obj.content_type,
		"file_size": obj.size,
		"storage_backend": obj.backend,
		"storage_key": obj.key,
	}
