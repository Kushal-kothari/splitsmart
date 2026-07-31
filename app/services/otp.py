import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from flask import current_app

from app.extensions import db
from app.models import OtpCode


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def generate_otp(email: str) -> str:
    """Create and persist a fresh OTP for an email, invalidating prior unconsumed codes."""
    email = email.strip().lower()
    code = f"{secrets.randbelow(1_000_000):06d}"

    OtpCode.query.filter_by(email=email, consumed_at=None).update({"consumed_at": datetime.utcnow()})

    ttl = current_app.config["OTP_TTL_SECONDS"]
    otp = OtpCode(
        email=email,
        code_hash=_hash_code(code),
        expires_at=datetime.utcnow() + timedelta(seconds=ttl),
    )
    db.session.add(otp)
    db.session.commit()
    return code


class OtpResult:
    OK = "ok"
    EXPIRED = "expired"
    INVALID = "invalid"
    LOCKED = "locked"
    NOT_FOUND = "not_found"

    def __init__(self, status):
        self.status = status

    @property
    def ok(self):
        return self.status == OtpResult.OK


def verify_otp(email: str, code: str) -> OtpResult:
    email = email.strip().lower()
    otp = (
        OtpCode.query.filter_by(email=email, consumed_at=None)
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if otp is None:
        return OtpResult(OtpResult.NOT_FOUND)

    max_attempts = current_app.config["OTP_MAX_ATTEMPTS"]
    if otp.attempts >= max_attempts:
        return OtpResult(OtpResult.LOCKED)

    if datetime.utcnow() > otp.expires_at:
        return OtpResult(OtpResult.EXPIRED)

    otp.attempts += 1
    if not hmac.compare_digest(otp.code_hash, _hash_code(code.strip())):
        db.session.commit()
        return OtpResult(OtpResult.INVALID)

    otp.consumed_at = datetime.utcnow()
    db.session.commit()
    return OtpResult(OtpResult.OK)
