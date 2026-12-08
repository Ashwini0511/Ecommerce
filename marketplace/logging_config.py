import logging
from logging.handlers import RotatingFileHandler

_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"


def configure_logging(app):
    """Stdout handler always (journald/Docker/CloudWatch friendly); optional rotating file."""
    if app.config["TESTING"]:
        return
    level = getattr(logging, app.config["LOG_LEVEL"], logging.INFO)
    app.logger.setLevel(level)
    if getattr(app, "_marketplace_logging", False):
        return
    app.logger.handlers.clear()
    stream = logging.StreamHandler()
    stream.setFormatter(logging.Formatter(_FORMAT))
    app.logger.addHandler(stream)
    if app.config.get("LOG_FILE"):
        fh = RotatingFileHandler(app.config["LOG_FILE"], maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        fh.setFormatter(logging.Formatter(_FORMAT))
        app.logger.addHandler(fh)
    app._marketplace_logging = True
    if app.config.get("EPHEMERAL_SECRET_KEY"):
        app.logger.warning("SECRET_KEY not set: using an ephemeral key (sessions reset on restart). Set it in .env.")
