"""Private Supabase Storage adapter for AI Model Lab artifacts.

The service-role key is read only from the backend environment and is never
returned to clients. All callers must authorize project ownership before
reading or writing an object.
"""
import os
import re
from urllib.parse import quote

import requests


class StorageConfigurationError(RuntimeError):
    pass


class StorageOperationError(RuntimeError):
    pass


def _settings():
    base_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("ML_LAB_STORAGE_BUCKET", "ai-model-lab").strip()
    if not base_url or not service_key:
        raise StorageConfigurationError(
            "AI Model Lab storage is not configured on the server"
        )
    if not bucket:
        raise StorageConfigurationError("AI Model Lab storage bucket is not configured")
    return base_url, service_key, bucket


def _object_key(key):
    if not isinstance(key, str) or not key or key.startswith("/"):
        raise ValueError("Invalid storage object key")
    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid storage object key")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", key):
        raise ValueError("Invalid storage object key")
    return key


def _headers(service_key, content_type=None):
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def upload_bytes(key, content, content_type="application/octet-stream"):
    base_url, service_key, bucket = _settings()
    key = _object_key(key)
    url = (
        f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/"
        f"{quote(key, safe='/')}"
    )
    headers = _headers(service_key, content_type)
    headers["x-upsert"] = "true"
    try:
        response = requests.post(
            url, headers=headers, data=content, timeout=(5, 60)
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise StorageOperationError("Could not save an AI Model Lab file") from exc
    return key


def download_bytes(key):
    base_url, service_key, bucket = _settings()
    key = _object_key(key)
    url = (
        f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/"
        f"{quote(key, safe='/')}"
    )
    try:
        response = requests.get(
            url, headers=_headers(service_key), timeout=(5, 60)
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        if getattr(getattr(exc, "response", None), "status_code", None) == 404:
            raise FileNotFoundError("Stored AI Model Lab file was not found") from exc
        raise StorageOperationError("Could not read an AI Model Lab file") from exc
    return response.content


def delete_objects(*keys):
    normalized = [_object_key(key) for key in keys if key]
    if not normalized:
        return
    base_url, service_key, bucket = _settings()
    url = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}"
    try:
        response = requests.delete(
            url,
            headers={**_headers(service_key), "Content-Type": "application/json"},
            json={"prefixes": normalized},
            timeout=(5, 30),
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise StorageOperationError("Could not delete AI Model Lab files") from exc


def list_objects(prefix):
    base_url, service_key, bucket = _settings()
    prefix = _object_key(prefix).rstrip("/")
    url = f"{base_url}/storage/v1/object/list/{quote(bucket, safe='')}"
    found = []

    def walk(folder):
        offset = 0
        while True:
            response = requests.post(
                url,
                headers={**_headers(service_key), "Content-Type": "application/json"},
                json={
                    "prefix": folder + "/",
                    "limit": 100,
                    "offset": offset,
                    "sortBy": {"column": "name", "order": "asc"},
                },
                timeout=(5, 30),
            )
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list) or not rows:
                break
            for row in rows:
                name = row.get("name") if isinstance(row, dict) else None
                if not name or name in {".", ".."} or "/" in name:
                    continue
                object_path = f"{folder}/{name}"
                # Supabase represents folders without an object id.
                if row.get("id") is None:
                    walk(object_path)
                else:
                    found.append(object_path)
            if len(rows) < 100:
                break
            offset += len(rows)

    try:
        walk(prefix)
    except (requests.RequestException, ValueError) as exc:
        raise StorageOperationError("Could not list AI Model Lab files") from exc
    return found

def delete_prefix(prefix):
    objects = list_objects(prefix)
    for start in range(0, len(objects), 100):
        delete_objects(*objects[start:start + 100])
