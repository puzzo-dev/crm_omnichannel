"""S3-compatible storage — AWS S3 · MinIO · Cloudflare R2.

R2 is just this backend pointed at a Cloudflare endpoint; there is no separate
code path. Private objects are served through a permission-checked proxy
(``crm_omnichannel.api.media.get``) that resolves a short-lived presigned URL;
public buckets use ``s3_public_base_url`` directly.
"""

from __future__ import annotations

import mimetypes
import uuid

import frappe

from crm_omnichannel.storage import StorageBackend, StoredObject

_SETTINGS = "Omnichannel Settings"


class S3Storage(StorageBackend):
	name = "s3"

	def __init__(self):
		self._settings = frappe.get_cached_doc(_SETTINGS)
		self._bucket = self._settings.s3_bucket
		self._prefix = (self._settings.s3_path_prefix or "").lstrip("/")
		self._public_base = (self._settings.s3_public_base_url or "").rstrip("/")
		self._presign_expiry = int(self._settings.s3_presign_expiry or 3600)

	def _client(self):
		import boto3

		return boto3.client(
			"s3",
			endpoint_url=self._settings.s3_endpoint_url or None,
			region_name=self._settings.s3_region or None,
			aws_access_key_id=self._settings.get_password("s3_access_key_id"),
			aws_secret_access_key=self._settings.get_password("s3_secret_access_key"),
		)

	def _build_key(self, filename: str, content_type: str) -> str:
		ext = ""
		if "." in filename:
			ext = "." + filename.rsplit(".", 1)[-1]
		elif content_type:
			ext = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
		site = frappe.local.site.replace(".", "-")
		return f"{self._prefix}{site}/{uuid.uuid4().hex}{ext}"

	def put(
		self,
		content: bytes,
		*,
		filename: str,
		content_type: str,
		is_private: bool = True,
		attach_to: tuple[str, str] | None = None,
	) -> StoredObject:
		key = self._build_key(filename, content_type)
		self._client().put_object(
			Bucket=self._bucket, Key=key, Body=content, ContentType=content_type
		)
		return StoredObject(
			backend=self.name,
			key=key,
			url=self.url(key, is_private=is_private),
			size=len(content),
			content_type=content_type,
			file_name=filename,
			file_doc=None,
		)

	def url(self, key: str, *, is_private: bool = True, expires: int | None = None) -> str:
		if not is_private and self._public_base:
			return f"{self._public_base}/{key}"
		return self._client().generate_presigned_url(
			"get_object",
			Params={"Bucket": self._bucket, "Key": key},
			ExpiresIn=expires or self._presign_expiry,
		)

	def open(self, key: str) -> bytes:
		return self._client().get_object(Bucket=self._bucket, Key=key)["Body"].read()

	def delete(self, key: str) -> None:
		self._client().delete_object(Bucket=self._bucket, Key=key)
