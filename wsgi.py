"""Production WSGI entry point: `gunicorn wsgi:app` (APP_ENV=production)."""
from marketplace import create_app

app = create_app()
