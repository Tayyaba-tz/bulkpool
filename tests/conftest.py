import os

import pytest

# Tests only ever use TEST_DATABASE_URL, so they cannot touch a real database by accident.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/bulkpool_test"
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "base")  # proves downgrades work
    command.upgrade(config, "head")
