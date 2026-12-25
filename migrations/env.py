from alembic import context
from sqlalchemy import create_engine

from app.config import get_settings


def run() -> None:
    url = get_settings().database_url.split("://", 1)[1]
    engine = create_engine(f"postgresql+psycopg://{url}")
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
