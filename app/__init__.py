from flask import Flask, g, redirect, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import Config
from app.extensions import db, migrate


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)

    from app.auth import bp as auth_bp
    from app.auth.routes import load_logged_in_user
    from app.groups import bp as groups_bp
    from app.expenses import bp as expenses_bp
    from app.settlements import bp as settlements_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(settlements_bp)

    app.before_request(load_logged_in_user)

    @app.route("/")
    def root():
        if g.user is None:
            return redirect(url_for("auth.login"))
        return redirect(url_for("groups.index"))

    @app.context_processor
    def inject_user():
        return {"current_user": g.get("user")}

    return app
