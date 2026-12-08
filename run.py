"""Development server only. Production uses gunicorn (wsgi:app)."""
from marketplace import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
