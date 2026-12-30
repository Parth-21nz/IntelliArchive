"""Private originals, with the same API in local and Supabase modes."""
import re
from urllib.parse import quote

import httpx

from .config import settings


class StorageError(Exception):
    pass


def object_key(owner_id, document_id):
    if not all(re.fullmatch(r"[0-9a-f]{32}", part) for part in [owner_id, document_id]):
        raise ValueError("Invalid private object identifier.")
    return f"{owner_id}/{document_id}"


def headers():
    key = settings.supabase_storage_key
    result = {"apikey": key}
    # Legacy service-role JWTs also use Authorization; new secret keys use apikey.
    if key.startswith("eyJ") and len(key.split(".")) == 3:
        result["Authorization"] = f"Bearer {key}"
    return result


def request(method, suffix, *, content_type=None, **kwargs):
    try:
        request_headers = headers()
        if content_type:
            request_headers["Content-Type"] = content_type
        with httpx.Client(timeout=60) as client:
            result = client.request(method, f"{settings.supabase_url}/storage/v1/{suffix}", headers=request_headers, **kwargs)
        if result.status_code >= 400:
            raise StorageError(f"Private storage returned HTTP {result.status_code}. Check the bucket and backend storage credentials.")
        return result
    except httpx.HTTPError:
        raise StorageError("Private storage could not be reached. Try again shortly.") from None


def write(owner_id, document_id, content, file_type):
    key = object_key(owner_id, document_id)
    if settings.storage_backend == "local":
        settings.files.mkdir(parents=True, exist_ok=True)
        (settings.files / document_id).write_bytes(content)
        return
    # MIME is passed via the request content header, not supplied by the original filename.
    bucket = quote(settings.storage_bucket, safe="")
    request("POST", f"object/{bucket}/{key}", content=content,
            content_type={"pdf": "application/pdf", "md": "text/markdown", "txt": "text/plain"}[file_type])


def read(owner_id, document_id):
    key = object_key(owner_id, document_id)
    if settings.storage_backend == "local":
        return (settings.files / document_id).read_bytes()
    bucket = quote(settings.storage_bucket, safe="")
    result = request("GET", f"object/authenticated/{bucket}/{key}")
    if len(result.content) > settings.upload_limit:
        raise StorageError("The stored object exceeds the document size limit.")
    return result.content


def signed_url(owner_id, document_id):
    key = object_key(owner_id, document_id)
    bucket = quote(settings.storage_bucket, safe="")
    response = request("POST", f"object/sign/{bucket}/{key}", json={"expiresIn": 60})
    try:
        path = response.json()["signedURL"]
        # Never accept an arbitrary redirect host from a storage response.
        if not isinstance(path, str) or not path.startswith(f"/object/sign/{bucket}/{key}?"):
            raise ValueError()
        return f"{settings.supabase_url}/storage/v1{path}"
    except (KeyError, ValueError, TypeError):
        raise StorageError("Private storage returned an invalid download link.") from None


def delete(owner_id, document_id):
    key = object_key(owner_id, document_id)
    if settings.storage_backend == "local":
        (settings.files / document_id).unlink(missing_ok=True)
        return
    request("DELETE", f"object/{quote(settings.storage_bucket, safe='')}", json={"prefixes": [key]})
