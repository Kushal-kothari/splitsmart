import logging

from flask import current_app

logger = logging.getLogger("splitsmart.email")


def send_otp_email(to_email: str, code: str) -> None:
    backend = current_app.config["EMAIL_BACKEND"]
    if backend == "console":
        logger.info("OTP for %s: %s", to_email, code)
        print(f"[SplitSmart OTP] {to_email} -> {code}")
        return
    if backend == "resend":
        _send_via_resend(to_email, code)
        return
    raise ValueError(f"Unknown EMAIL_BACKEND: {backend}")


def _send_via_resend(to_email: str, code: str) -> None:
    import requests

    api_key = current_app.config["RESEND_API_KEY"]
    if not api_key:
        raise RuntimeError("RESEND_API_KEY is not set but EMAIL_BACKEND=resend")

    resp = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "from": current_app.config["EMAIL_FROM"],
            "to": [to_email],
            "subject": "Your SplitSmart login code",
            "text": f"Your SplitSmart login code is {code}. It expires in 10 minutes.",
        },
        timeout=10,
    )
    resp.raise_for_status()
