from flask import Blueprint

bp = Blueprint("settlements", __name__)

from app.settlements import routes  # noqa: E402,F401
