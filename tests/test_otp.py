from datetime import datetime, timedelta

from app.extensions import db
from app.models import OtpCode
from app.services.otp import OtpResult, generate_otp, verify_otp


def test_generate_otp_is_six_digits(app):
    code = generate_otp("user@example.com")
    assert len(code) == 6
    assert code.isdigit()


def test_generate_otp_persists_hashed_not_plaintext(app):
    code = generate_otp("user@example.com")
    otp = OtpCode.query.filter_by(email="user@example.com").first()
    assert otp.code_hash != code
    assert len(otp.code_hash) == 64  # sha256 hex digest


def test_verify_otp_correct_code_succeeds(app):
    code = generate_otp("user@example.com")
    result = verify_otp("user@example.com", code)
    assert result.status == OtpResult.OK


def test_verify_otp_wrong_code_fails(app):
    generate_otp("user@example.com")
    result = verify_otp("user@example.com", "000000")
    assert result.status == OtpResult.INVALID


def test_verify_otp_no_pending_code(app):
    result = verify_otp("nobody@example.com", "123456")
    assert result.status == OtpResult.NOT_FOUND


def test_verify_otp_expired(app):
    code = generate_otp("user@example.com")
    otp = OtpCode.query.filter_by(email="user@example.com").first()
    otp.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.session.commit()

    result = verify_otp("user@example.com", code)
    assert result.status == OtpResult.EXPIRED


def test_verify_otp_locked_after_max_attempts(app):
    code = generate_otp("user@example.com")
    max_attempts = app.config["OTP_MAX_ATTEMPTS"]

    for _ in range(max_attempts):
        verify_otp("user@example.com", "000000")

    result = verify_otp("user@example.com", code)
    assert result.status == OtpResult.LOCKED


def test_generate_otp_invalidates_prior_codes(app):
    old_code = generate_otp("user@example.com")
    generate_otp("user@example.com")

    result = verify_otp("user@example.com", old_code)
    assert result.status == OtpResult.INVALID


def test_verify_otp_cannot_reuse_consumed_code(app):
    code = generate_otp("user@example.com")
    first = verify_otp("user@example.com", code)
    assert first.status == OtpResult.OK

    second = verify_otp("user@example.com", code)
    assert second.status == OtpResult.NOT_FOUND
