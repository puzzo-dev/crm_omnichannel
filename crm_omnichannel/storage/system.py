"""System storage — the local Frappe File. Default backend, zero config."""

from __future__ import annotations

import frappe
from frappe.utils.file_manager import save_file

from crm_omnichannel.storage import StorageBackend, StoredObject


class SystemStorage(StorageBackend):
	name = "system"

	def put(
		self,
		content: bytes,
		*,
		filename: str,
		content_type: str,
		is_private: bool = True,
		attach_to: tuple[str, str] | None = None,
	) -> StoredObject:
		dt, dn = attach_to or (None, None)
		file_doc = save_file(
			fname=filename,
			content=content,
			dt=dt,
			dn=dn,
			is_private=1 if is_private else 0,
		)
		return StoredObject(
			backend=self.name,
			key=file_doc.name,
			url=file_doc.file_url,
			size=len(content),
			content_type=content_type,
			file_name=file_doc.file_name,
			file_doc=file_doc.name,
		)

	def url(self, key: str, *, is_private: bool = True, expires: int | None = None) -> str:
		return frappe.db.get_value("File", key, "file_url") or ""

	def open(self, key: str) -> bytes:
		return frappe.get_doc("File", key).get_content()

	def delete(self, key: str) -> None:
		if frappe.db.exists("File", key):
			frappe.delete_doc("File", key, force=True, ignore_permissions=True)
