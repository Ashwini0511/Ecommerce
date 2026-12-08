import click
from flask import current_app

from .extensions import db
from .models import ROLE_ADMIN, User


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt=True)
    @click.password_option()
    def create_admin(email, name, password):
        """Create (or promote) the platform Super Admin account."""
        from werkzeug.security import generate_password_hash
        email = email.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            user.role, user.is_active_flag = ROLE_ADMIN, True
            user.password_hash = generate_password_hash(password)
            click.echo(f"Existing user {email} promoted to admin and password updated.")
        else:
            db.session.add(User(name=name.strip(), email=email, role=ROLE_ADMIN,
                                password_hash=generate_password_hash(password)))
            click.echo(f"Admin {email} created.")
        db.session.commit()

    @app.cli.command("seed-demo")
    @click.option("--password", default="Demo@12345", show_default=True,
                  help="Password for the demo accounts (development only).")
    def seed_demo(password):
        """Load demo categories, attributes, sellers and pottery products (development only)."""
        if current_app.config["ENV_NAME"] == "production":
            raise click.ClickException("seed-demo is disabled in production.")
        from .demo import seed
        summary = seed(password)
        click.echo(summary)
