"""Pluggable media storage for channel attachments.

One interface, two deployments:
  - SystemStorage  → the local Frappe File (default, zero config)
  - S3Storage      → any S3-compatible bucket (AWS S3 / MinIO / Cloudflare R2)

The active backend is read from ``Omnichannel Settings.storage_backend``. Callers
use :func:`get_storage_backend` and never import a concrete backend directly.
"""

from __future__ import annotations

from dataclasses import dataclass

import frappe


@dataclass
class StoredObject:
	backend: str
	key: str
	url: str
	size: int
	content_type: str
	file_name: str
	file_doc: str | None = None  # name of the Frappe File, when one was created


class StorageBackend:
	name = "base"

	def put(
		self,
		content: bytes,
		*,
		filename: str,
		content_type: str,
		is_private: bool = True,
		attach_to: tuple[str, str] | None = None,
	) -> StoredObject:
		raise NotImplementedError

	def url(self, key: str, *, is_private: bool = True, expires: int | None = None) -> str:
		raise NotImplementedError

	def open(self, key: str) -> bytes:
		raise NotImplementedError

	def delete(self, key: str) -> None:
		raise NotImplementedError


def get_storage_backend() -> StorageBackend:
	"""Resolve the configured backend. Defaults to System when unset."""
	backend = (frappe.db.get_single_value("Omnichannel Settings", "storage_backend") or "System").strip()
	if backend == "S3-Compatible":
		from crm_omnichannel.storage.s3 import S3Storage

		return S3Storage()
	from crm_omnichannel.storage.system import SystemStorage

	return SystemStorage()
