from flask import render_template
from flask_limiter.errors import RateLimitExceeded
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from .extensions import db


def _render(code, title, message):
    return render_template("errors/error.html", code=code, title=title, message=message), code


def register_error_handlers(app):
    @app.errorhandler(CSRFError)
    def csrf_error(err):
        app.logger.info("CSRF rejected: %s", err.description)
        return _render(400, "Security check failed",
                       "Your form has expired or is invalid. Go back, refresh the page and try again.")

    @app.errorhandler(RateLimitExceeded)
    def rate_limited(_):
        return _render(429, "Too many attempts", "Please wait a few minutes before trying again.")

    for code, title, msg in (
        (400, "Bad request", "The request could not be understood."),
        (403, "Access denied", "You do not have permission to view this page."),
        (404, "Page not found", "The page you are looking for does not exist or has moved."),
        (405, "Method not allowed", "That action is not allowed for this page."),
        (413, "File too large", "The uploaded file exceeds the allowed size."),
    ):
        app.register_error_handler(code, lambda _e, c=code, t=title, m=msg: _render(c, t, m))

    @app.errorhandler(Exception)
    def server_error(err):
        if isinstance(err, HTTPException):
            return err
        db.session.rollback()
        app.logger.exception("Unhandled exception")
        return _render(500, "Something went wrong", "An unexpected error occurred. Please try again later.")
