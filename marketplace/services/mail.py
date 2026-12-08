"""Outbound email. `console` backend logs the message (development/tests); `smtp` works with Amazon SES SMTP."""
import smtplib
from email.message import EmailMessage

from flask import current_app


def send_mail(to, subject, body):
    """Send a plain-text email. Never raises: failures are logged so a mail outage cannot break checkout."""
    cfg = current_app.config
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, cfg["MAIL_DEFAULT_SENDER"], to
    msg.set_content(body)
    try:
        if cfg["MAIL_BACKEND"] == "smtp":
            with smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=15) as smtp:
                if cfg["MAIL_USE_TLS"]:
                    smtp.starttls()
                if cfg["MAIL_USERNAME"]:
                    smtp.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
                smtp.send_message(msg)
        else:
            current_app.logger.info("[mail:console] To=%s Subject=%s\n%s", to, subject, body)
            outbox = current_app.extensions.setdefault("mail_outbox", [])
            outbox.append({"to": to, "subject": subject, "body": body})
        return True
    except Exception:
        current_app.logger.exception("Could not send email to %s", to)
        return False
