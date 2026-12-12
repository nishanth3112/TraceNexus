from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from trace_nexus.config import settings
from trace_nexus.db.models import Base

if context.config.config_file_name and not context.config.attributes.get("skip_logging"):
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def run_migrations_online() -> None:
    engine = create_engine(settings.database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
