import re
from functools import wraps

from flask import flash, g, redirect, render_template, request, session, url_for

from app.auth import bp
from app.extensions import db
from app.models import User
from app.services.email import send_otp_email
from app.services.otp import OtpResult, generate_otp, verify_otp

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = User.query.get(user_id) if user_id else None


@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.values.get("next", "")

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not EMAIL_RE.match(email):
            flash("Enter a valid email address.")
            return render_template("auth/login.html", next=next_url, email=email)

        code = generate_otp(email)
        send_otp_email(email, code)
        session["otp_email"] = email
        return redirect(url_for("auth.verify", next=next_url))

    return render_template("auth/login.html", next=next_url)


@bp.route("/verify", methods=["GET", "POST"])
def verify():
    email = session.get("otp_email")
    next_url = request.values.get("next", "")
    if not email:
        return redirect(url_for("auth.login", next=next_url))

    if request.method == "POST":
        code = request.form.get("code", "")
        result = verify_otp(email, code)

        if result.status == OtpResult.OK:
            user = User.query.filter_by(email=email).first()
            if user is None:
                user = User(email=email)
                db.session.add(user)
                db.session.commit()
            session.pop("otp_email", None)
            session["user_id"] = user.id
            return redirect(next_url or url_for("groups.index"))

        messages = {
            OtpResult.EXPIRED: "That code expired. Request a new one.",
            OtpResult.INVALID: "Incorrect code, try again.",
            OtpResult.LOCKED: "Too many attempts. Request a new code.",
            OtpResult.NOT_FOUND: "No pending code found. Request a new one.",
        }
        flash(messages.get(result.status, "Something went wrong."))

    return render_template("auth/verify.html", email=email, next=next_url)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
