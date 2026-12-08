"""WSGI/compat entry point: `gunicorn app:app` or `flask --app app run`."""
from marketplace import create_app

app = create_app()
