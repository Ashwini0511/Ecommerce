"""Application factory."""
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import BASE_DIR, build_config, resolve_environment
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name=None, overrides=None):
    env = resolve_environment(config_name)
    if env != "testing":
        load_dotenv(BASE_DIR / ".env", override=False)

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.from_mapping(build_config(env))
    if overrides:
        app.config.update(overrides)

    from .logging_config import configure_logging
    configure_logging(app)

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(BASE_DIR / "migrations"))
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.init_app(app)

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    from .templating import register_templating
    register_templating(app)

    from . import models  # noqa: F401  (register tables on metadata)
    from .blueprints import register_blueprints
    from .cli import register_cli
    from .errors import register_error_handlers
    register_blueprints(app)
    register_error_handlers(app)
    register_cli(app)

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        from flask import request
        if app.config["ENV_NAME"] == "production" and request.is_secure:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return resp

    if env != "testing":
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        upload = Path(app.config["UPLOAD_FOLDER"]).resolve()
        if Path(app.static_folder).resolve() not in upload.parents:
            # Product images are stored as 'Uploads/<file>' and served through /static until the storage service (Phase 7).
            app.logger.warning("UPLOAD_FOLDER is outside the static folder: uploaded images will not be served.")
    return app
