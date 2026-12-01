import os

import pytest

os.environ["testing"] = "actions"

from statsservice.bootstrap import application  # noqa: E402
from statsservice.bootstrap import db as _db  # noqa: E402


@pytest.fixture(scope="session")
def app():
    """Session-wide test `Flask` application."""
    application.config["ACTIVE_BLUEPRINTS"] = ["stats_bp", "admin_bp", "root_bp"]
    from app import application as app

    app.config["TESTING"] = True

    return app


@pytest.fixture(scope="session")
def db(app):
    """Session-wide test database."""

    with app.app_context():
        _db.create_all()
    yield _db
    with app.app_context():
        _db.session.remove()
        _db.drop_all()


@pytest.fixture(scope="function")
def session(app, db):
    """Creates a new database session for a test."""
    with app.app_context():
        yield db.session
        db.session.rollback()
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()
        db.session.remove()
