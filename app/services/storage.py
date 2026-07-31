import os
import uuid

from flask import current_app


def save_receipt_image(file_storage) -> str:
    """Save an uploaded receipt image and return a URL/path usable in <img src>."""
    backend = current_app.config["STORAGE_BACKEND"]
    ext = os.path.splitext(file_storage.filename or "")[1].lower() or ".jpg"
    key = f"{uuid.uuid4()}{ext}"

    if backend == "local":
        receipts_dir = os.path.join(current_app.static_folder, "receipts")
        os.makedirs(receipts_dir, exist_ok=True)
        dest = os.path.join(receipts_dir, key)
        file_storage.save(dest)
        return f"/static/receipts/{key}"

    if backend == "s3":
        return _save_via_s3(file_storage, key)

    raise ValueError(f"Unknown STORAGE_BACKEND: {backend}")


def _save_via_s3(file_storage, key: str) -> str:
    import boto3

    cfg = current_app.config
    client = boto3.client(
        "s3",
        endpoint_url=cfg["S3_ENDPOINT_URL"] or None,
        aws_access_key_id=cfg["S3_ACCESS_KEY_ID"],
        aws_secret_access_key=cfg["S3_SECRET_ACCESS_KEY"],
    )
    client.upload_fileobj(
        file_storage,
        cfg["S3_BUCKET"],
        key,
        ExtraArgs={"ContentType": file_storage.mimetype or "image/jpeg"},
    )
    base = cfg["S3_PUBLIC_BASE_URL"].rstrip("/")
    return f"{base}/{key}"


def read_image_bytes_and_media_type(file_storage):
    """Read bytes + a Claude-compatible media type from an in-memory upload for the vision call."""
    data = file_storage.read()
    file_storage.stream.seek(0)
    mimetype = file_storage.mimetype or "image/jpeg"
    if mimetype not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
        mimetype = "image/jpeg"
    return data, mimetype
