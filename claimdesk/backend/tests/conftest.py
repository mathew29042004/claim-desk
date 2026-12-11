import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from claimdesk.db.models import Base
from claimdesk.seed import seed_demo
from claimdesk.settings import Settings

PASSWORD = "test-password"
TEST_DB = "claimdesk_test"


@pytest.fixture(scope="session")
def urls():
    # makes an empty test database, gives back the app and migrator urls
    settings = Settings()
    app_url = make_url(settings.database_url.get_secret_value())
    migrator_url = make_url(settings.migration_url.get_secret_value())

    admin = create_engine(migrator_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DB}"))
    admin.dispose()

    app_url = app_url.set(database=TEST_DB).render_as_string(hide_password=False)
    migrator_url = migrator_url.set(database=TEST_DB).render_as_string(hide_password=False)
    config = Config("alembic.ini")
    config.attributes["url"] = migrator_url
    command.upgrade(config, "head")
    return app_url, migrator_url


@pytest.fixture(scope="session")
def migrator_engine(urls):
    engine = create_engine(urls[1])
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_engine(urls):
    engine = create_engine(urls[0])
    yield engine
    engine.dispose()


@pytest.fixture
def clean_db(migrator_engine):
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with migrator_engine.begin() as connection:
        # the payments trigger refuses deletes, TRUNCATE is fine
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def sessions(app_engine, clean_db):
    return sessionmaker(app_engine)


@pytest.fixture
def seeded(sessions):
    with sessions.begin() as session:
        seed_demo(session, PASSWORD)
