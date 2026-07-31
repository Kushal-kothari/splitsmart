import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(os.getcwd(), "splitsmart.db")
    )
    # Render/Heroku give postgres:// or postgresql://; we use the psycopg3 driver.
    if SQLALCHEMY_DATABASE_URI.startswith("postgres://"):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace(
            "postgres://", "postgresql+psycopg://", 1
        )
    elif SQLALCHEMY_DATABASE_URI.startswith("postgresql://"):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")

    # "console" prints OTP codes to stdout/logs instead of sending real email.
    # Set to "resend" (with RESEND_API_KEY) for real delivery.
    EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "console")
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
    EMAIL_FROM = os.environ.get("EMAIL_FROM", "SplitSmart <noreply@splitsmart.local>")

    # "local" stores receipt images on disk under app/static/receipts.
    # Set to "s3" (with the S3_* vars) for R2/S3-compatible object storage.
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local")
    S3_BUCKET = os.environ.get("S3_BUCKET", "")
    S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "")
    S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "")
    S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "")
    S3_PUBLIC_BASE_URL = os.environ.get("S3_PUBLIC_BASE_URL", "")

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10MB receipt photo cap

    OTP_TTL_SECONDS = 10 * 60
    OTP_MAX_ATTEMPTS = 5

    # Railway/Render/Fly all put the app behind a reverse proxy that terminates
    # TLS, so Flask needs to trust X-Forwarded-* headers to know a request was
    # HTTPS (for url_for(..., _external=True) and secure cookies) and the
    # real client IP. Only enable behind a proxy you control.
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "false").lower() == "true"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
