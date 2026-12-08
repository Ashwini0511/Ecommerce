import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from marketplace import create_app
from marketplace.demo import seed
from marketplace.extensions import db

PW = "Demo#12345"


@pytest.fixture()
def app(tmp_path):
    app = create_app("testing", overrides={"UPLOAD_FOLDER": str(tmp_path)})
    with app.app_context():
        db.create_all()
        seed(PW)
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, password=PW):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


@pytest.fixture()
def as_admin(client):
    login(client, "admin@example.com")
    return client


@pytest.fixture()
def as_customer(client):
    login(client, "customer@example.com")
    return client


@pytest.fixture()
def as_seller(client):
    login(client, "seller1@example.com")
    return client
