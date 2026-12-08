"""Management CLI: `python manage.py db migrate|upgrade ...`, `python manage.py init-db`."""
from flask.cli import FlaskGroup

from marketplace import create_app

cli = FlaskGroup(create_app=create_app)

if __name__ == "__main__":
    cli()
